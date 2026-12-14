from flask import Flask, jsonify, request
from sqlalchemy import select, exc, func, desc
from models import Policial, db_session, Viatura, Checklist_Turno, Itens_Manutencao, Ordem_Itens, \
    Ordem_Servico, Carro_Modelo, Cargo_Oficial, Categoria, Falha_Viatura
import os
from dotenv import load_dotenv
# gera token
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity, get_jwt, \
    verify_jwt_in_request
import random
from datetime import timedelta, datetime
from flask_pydantic_spec import FlaskPydanticSpec, Request, Response
from functools import wraps
from schemas import *
from math import isfinite

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
app.config["JWT_SECRET_KEY"] = os.getenv("JWT_SECRET_KEY", "dev-secret-change-me")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(minutes=40)
app.config["JWT_TOKEN_LOCATION"] = ["headers"]
jwt = JWTManager(app)

spec = FlaskPydanticSpec(
    "flask",
    title="API de Gerenciamento de Frota",
    version="1.0.0"
)


def gerar_codigo(tipo='nenhum', contagem=0):
    lista_codigo = []
    lista = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]
    for i in range(contagem):
        lista_codigo.append(random.choice(lista))
    variavel = "".join(lista_codigo)
    if tipo.upper() == 'NENHUM':
        return 'error'
    elif tipo.upper() == 'PM':
        return "PM-" + variavel
    elif tipo.upper() == 'VTR':
        return "VTR-" + variavel


@app.teardown_appcontext
def shutdown_session(exception=None):
    db_session.remove()


def role_required(papel_exigido):
    def decorator(f):

        @wraps(f)
        def decorated_function(*args, **kwargs):

            verify_jwt_in_request()

            id_policial = int(get_jwt_identity())

            policial = db_session.get(
                Policial, id_policial
            )

            if not policial:
                return jsonify({
                    "msg": "Policial não encontrado"
                }), 401

            if policial.papel != papel_exigido:
                return jsonify({
                    "msg": "Acesso negado"
                }), 403

            return f(*args, **kwargs)

        return decorated_function

    return decorator


@jwt.unauthorized_loader
def token_ausente(motivo):
    return jsonify({
        "msg": "Token não informado"
    }), 401


@jwt.invalid_token_loader
def token_invalido(motivo):
    return jsonify({
        "msg": "Token invalido"
    }), 401


@jwt.expired_token_loader
def token_expirado(jwt_header, jwt_payload):
    return jsonify({
        "msg": "Token expirado"
    }), 401


def cadastrar_falhas(checklist, viatura):
    problemas = []

    if checklist.nivel_oleo != 'alto':
        problemas.append('nivel_oleo')
    if checklist.status_pneu != 'ok':
        problemas.append('status_pneu')
    if checklist.giroflex == 'falta':
        problemas.append('giroflex')
    if checklist.sirene == 'falta':
        problemas.append('sirene')
    if checklist.radio == 'falta':
        problemas.append('radio')
    if checklist.kit_emergencia == 'falta':
        problemas.append('kit_emergencia')
    if checklist.relatorio_problema.strip().lower() not in ['', 'nenhum']:
        problemas.append('relatorio_problema')

    falha_banco = select(Falha_Viatura).where(
        Falha_Viatura.viatura_id == viatura.id_viatura,
        Falha_Viatura.status_falha != 'resolvida'
    ).with_for_update()

    result_falhas = db_session.execute(falha_banco).scalars().all()

    problemas_cadastrados = []

    for i in result_falhas:
        if i.problema != 'relatorio_problema':
            problemas_cadastrados.append(i.problema)
        elif i.checklist.relatorio_problema.strip().lower() == checklist.relatorio_problema.strip().lower():
            problemas_cadastrados.append(i.problema)

    quantidade = 0

    for problema in problemas:
        if problema not in problemas_cadastrados:
            new_falha = Falha_Viatura(
                viatura_id=viatura.id_viatura,
                checklist_id=checklist.id_checklist,
                problema=problema,
                status_falha='pendente'
            )

            db_session.add(new_falha)
            quantidade += 1

    if problemas or result_falhas:
        viatura.status_atual = 'alerta'

        for i in result_falhas:
            if i.status_falha == 'manutencao':
                viatura.status_atual = 'oficina'
                break

    return quantidade


# Cadastra o administrador inicial quando ainda não existe um
def inicializar_admin():
    try:
        # Verifica se já existe um administrador
        result_p = db_session.execute(select(Policial).where(Policial.papel == 'admin')).scalars().first()

        if result_p:
            return

        nome = os.getenv('ADMIN_NOME', '').strip()
        email = os.getenv('ADMIN_EMAIL', '').strip()
        senha = os.getenv('ADMIN_SENHA', '')

        # Verifica as credenciais iniciais
        if not nome or not email or not senha:
            raise RuntimeError(
                "Configure as credenciais do administrador no .env."
            )

        # Verifica se o e-mail já está cadastrado
        result_p = db_session.execute(
            select(Policial).where(Policial.email == email)
        ).scalars().first()

        if result_p:
            raise RuntimeError(
                "O e-mail do administrador inicial já está cadastrado."
            )

        # Verifica se existe um cargo administrativo
        result_c = db_session.execute(
            select(Cargo_Oficial).where(
                Cargo_Oficial.nome_cargo == 'Administrador do sistema',
                Cargo_Oficial.categoria == 'Administrativo'
            )
        ).scalars().first()

        # Cadastra o cargo caso não exista
        if not result_c:
            result_c = Cargo_Oficial(
                nome_cargo='Administrador do sistema',
                categoria='Administrativo'
            )

            db_session.add(result_c)
            db_session.flush()

        # Cadastra o policial administrador
        new_p = Policial(
            nome=nome,
            email=email,
            cargo_patente=result_c.id_cargo,
            matricula=gerar_codigo('pm', 5),
            papel='admin'
        )

        new_p.set_senha_hash(senha)

        db_session.add(new_p)
        db_session.commit()

        print("Administrador inicial cadastrado com sucesso!")

    except Exception:
        db_session.rollback()
        raise

    finally:
        db_session.remove()


@app.route('/get_policiais', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaPoliciais,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def get_policiais():
    """
    **API — Get policiais**

    ### Endpoint:
    GET /get_policiais

    ### Finalidade:
    Consulta todos os policiais cadastrados.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaPoliciais`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_p = select(Policial)
        result_policia = db.execute(sql_p).scalars()
        if not result_policia:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_p = []
        for p in result_policia:
            lista_p.append(p.serialize())
        return jsonify(lista_p), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_viaturas', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaViaturas,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def get_viaturas():
    """
    **API — Get viaturas**

    ### Endpoint:
    GET /get_viaturas

    ### Finalidade:
    Consulta todas as viaturas cadastradas e atualiza seus status
    conforme as ordens de serviço e os problemas identificados
    na última checklist de cada viatura.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Regras de atualização dos status:
    * **oficina:** existe ordem de serviço aceita ou em andamento.
    * **disponivel:** todas as ordens estão concluídas e todos
      os problemas identificados na última checklist foram resolvidos.
    * **alerta:** existem problemas sem resolução ou ordens
      ainda não concluídas.

    ### Respostas (JSON):
    * **200 OK:** `ListaViaturas`.
      - Lista de viaturas com os status atualizados.
      - Retorna uma lista vazia caso não existam viaturas.
    * **401 Unauthorized:** Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** Erro interno do servidor.
    """

    db = db_session()

    try:
        # Consulta todas as viaturas
        sql_v = select(Viatura)

        result_viatura = db.execute(
            sql_v
        ).scalars().all()

        lista_v = []

        for v in result_viatura:

            # Consulta todas as ordens de serviço relacionadas à viatura
            ordem_banco = (
                select(Ordem_Servico)
                .join(Falha_Viatura, Ordem_Servico.falha_id == Falha_Viatura.id_falha)
                .where(Falha_Viatura.viatura_id == v.id_viatura))

            lista_ordens = db.execute(ordem_banco).scalars().all()

            problemas = []
            problemas_concluidos = []
            em_oficina = False

            # Verifica as ordens de serviço
            for i in lista_ordens:
                problema = (i.falha.checklist_id, i.falha.problema)

                if problema not in problemas:
                    problemas.append(problema)

                if i.status_os == 'concluida':
                    problemas_concluidos.append(problema)

                if i.status_os in ['aceita', 'andamento']:
                    em_oficina = True

            # Verifica se todos os problemas possuem ordem concluída
            todas_ordens = True

            for problema in problemas:
                if problema not in problemas_concluidos:
                    todas_ordens = False
                    break

            # Verifica se existem ordens ainda não concluídas
            for i in lista_ordens:
                if i.status_os in ['solicitada', 'aceita', 'andamento']:
                    todas_ordens = False
                    break

            # Consulta a checklist mais recente da viatura
            checklist_banco = (select(Checklist_Turno)
                               .where(Checklist_Turno.viatura_id == v.id_viatura)
                               .order_by(Checklist_Turno.id_checklist.desc()))
            result_check = db.execute(checklist_banco).scalars().first()

            if result_check:

                problemas_atuais = []

                if result_check.nivel_oleo != 'alto':
                    problemas_atuais.append('nivel_oleo')

                if result_check.status_pneu != 'ok':
                    problemas_atuais.append('status_pneu')

                if result_check.giroflex == 'falta':
                    problemas_atuais.append('giroflex')

                if result_check.sirene == 'falta':
                    problemas_atuais.append('sirene')

                if result_check.radio == 'falta':
                    problemas_atuais.append('radio')

                if result_check.kit_emergencia == 'falta':
                    problemas_atuais.append('kit_emergencia')

                if (result_check.relatorio_problema or '').strip().lower() not in ['', 'nenhum']:
                    problemas_atuais.append('relatorio_problema')

                # Verifica se os problemas da última checklist foram resolvidos
                for problema in problemas_atuais:
                    if (result_check.id_checklist, problema) not in problemas_concluidos:
                        todas_ordens = False

            # Atualiza o status da viatura conforme as condições
            if em_oficina:
                v.status_atual = 'oficina'
            elif todas_ordens:
                v.status_atual = 'disponivel'
            else:
                v.status_atual = 'alerta'

            # Adiciona a viatura atualizada à lista
            lista_v.append(v.serialize())

        # Salva as alterações dos status
        db.commit()

        return jsonify(lista_v), 200

    except Exception as e:
        db.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_count_viatura/<string:var_status>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ContagemViatura,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def get_count_viatura(var_status):
    """
    **API — Get count viatura**

    ### Endpoint:
    GET /get_count_viatura/{var_status}

    ### Finalidade:
    Conta viaturas pelo status informado: disponivel, alerta ou oficina. Não desconta viaturas com turno aberto.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    * `var_status`: string — status da viatura.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ContagemViatura`.
    * **400 Bad Request:** `Mensagem`.
      - Status da viatura invalido
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    if var_status not in ['disponivel', 'oficina', 'alerta']:
        return jsonify({"msg": "Status da viatura invalido"}), 400

    db = db_session()
    try:
        # faz a contagem de checklists
        viatura_banco = select(func.count(Viatura.status_atual)).where(Viatura.status_atual == var_status)
        result_viat = db.execute(viatura_banco).scalar()
        print(result_viat)

        return jsonify(result_viat), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_count_falhas', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaFalhas,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def get_count_falhas():
    """
    **API — Get count falhas**

    ### Endpoint:
    GET /get_count_falhas

    ### Finalidade:
    Agrupa todas as falhas históricas por problema e calcula quantidade e percentual. Retorna lista vazia quando não há falhas.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaFalhas`.
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()

    try:
        # Consulta todas as falhas registradas
        falhas_banco = select(Falha_Viatura)
        result_falhas = db.execute(falhas_banco).scalars().all()
        motivos = {}

        # Agrupa as falhas pelo tipo de problema
        for i in result_falhas:
            nome = i.problema
            motivos[nome] = motivos.get(nome, 0) + 1

        total_falhas = sum(motivos.values())
        lista_falhas = []

        # Calcula o percentual de cada problema
        for nome, quantidade in motivos.items():
            percentual = (quantidade / total_falhas) * 100

            lista_falhas.append({
                "motivo": nome.replace("_", " ").capitalize(),
                "quantidade": quantidade,
                "percentual": round(percentual, 2)
            })

        lista_falhas.sort(
            key=lambda i: i["quantidade"],
            reverse=True
        )

        return jsonify(lista_falhas), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_itens', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaItens,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def get_itens():
    """
    **API — Get itens**

    ### Endpoint:
    GET /get_itens

    ### Finalidade:
    Consulta o catálogo de itens de manutenção.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaItens`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_i = select(Itens_Manutencao)

        result_itens = db.execute(sql_i).scalars()
        if not result_itens:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_i = []
        for i in result_itens:
            lista_i.append(i.serialize())
        return jsonify(lista_i), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_checklists', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaChecklists,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_checklists():
    """
    **API — Get checklists**

    ### Endpoint:
    GET /get_checklists

    ### Finalidade:
    Consulta todas as checklists, ordenadas por data decrescente. O Mobile depende desta consulta para identificar ocupação; o retorno atual não restringe o histórico de outros policiais.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaChecklists`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        checklists_banco = select(Checklist_Turno).order_by(Checklist_Turno.data_hora.desc())
        result_checklists = db.execute(checklists_banco).scalars()
        if not result_checklists:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_c = []
        for c in result_checklists:
            lista_c.append(c.serialize())
        return jsonify(lista_c), 200
    except Exception as e:
        db.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/info_checklist/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ChecklistResposta,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def info_checklist(var_id):
    """
    **API — Info checklist**

    ### Endpoint:
    GET /info_checklist/{var_id}

    ### Finalidade:
    Consulta uma checklist pelo ID. Permite acesso ao proprietário ou a administrador conforme papel do JWT.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ChecklistResposta`.
    * **400 Bad Request:** `Mensagem`.
      - Checklist não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()

    try:
        id_policial = int(get_jwt_identity())

        check_banco = select(Checklist_Turno).where(Checklist_Turno.id_checklist == int(var_id))

        result_check = db.execute(check_banco).scalars().first()

        if not result_check:
            return jsonify({'msg': "Checklist não encontrada"}), 400

        # Verifica se o policial possui acesso à checklist
        if result_check.policial_id != id_policial:
            if get_jwt().get("papel") != "admin":
                return jsonify({'msg': "Acesso negado"}), 403

        return jsonify(result_check.serialize()), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_checklist_id/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaChecklists,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_checklist_id(var_id):
    """
    **API — Get checklist id**

    ### Endpoint:
    GET /get_checklist_id/{var_id}

    ### Finalidade:
    Consulta o histórico do policial informado. Permite acesso ao próprio policial ou a administrador conforme papel do JWT. Retorna 400 quando não há registros.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaChecklists`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        id_policial = int(get_jwt_identity())

        if int(var_id) != id_policial:
            if get_jwt().get("papel") != "admin":
                return jsonify({
                    "msg": "Acesso negado"
                }), 403

        checklist_banco = select(Checklist_Turno).where(Checklist_Turno.policial_id == int(var_id)).order_by(
            Checklist_Turno.data_hora.desc())
        result_checklist = db.execute(checklist_banco).scalars().all()
        if not result_checklist:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_c = []
        for c in result_checklist:
            lista_c.append(c.serialize())
        return jsonify(lista_c), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_count_check/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ContagemChecklist,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_count_check(var_id):
    """
    **API — Get count check**

    ### Endpoint:
    GET /get_count_check/{var_id}

    ### Finalidade:
    Conta todas as checklists do policial informado, inclusive impedidas. A implementação atual não restringe o ID ao usuário autenticado.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ContagemChecklist`.
    * **400 Bad Request:** `Mensagem`.
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        # faz a contagem de checklists
        checklist_banco = select(func.count(Checklist_Turno.id_checklist)).where(
            Checklist_Turno.policial_id == int(var_id))
        result_checklist = db.execute(checklist_banco).scalar()

        print(result_checklist)

        return jsonify(result_checklist), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_dados_check/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ChecklistResposta,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_dados_check(var_id):
    """
    **API — Get dados check**

    ### Endpoint:
    GET /get_dados_check/{var_id}

    ### Finalidade:
    Consulta a última checklist do policial pelo maior ID, inclusive impedida. A implementação atual não restringe o ID ao usuário autenticado.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ChecklistResposta`.
    * **400 Bad Request:** `Mensagem`.
      - Checklist não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        # dados dentro das checklists
        checklist_dados = select(Checklist_Turno).where(Checklist_Turno.policial_id == int(var_id)).order_by(
            Checklist_Turno.id_checklist.desc())
        result_checklist_dados = db.execute(checklist_dados).scalars().first()

        if not result_checklist_dados:
            return jsonify({'msg': "Checklist não encontrada"}), 400

        return jsonify(result_checklist_dados.serialize()), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_ordem', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaOrdens,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def get_ordem():
    """
    **API — Get ordem**

    ### Endpoint:
    GET /get_ordem

    ### Finalidade:
    Consulta todas as ordens de serviço com falha e policial relacionados. Atualmente não filtra pelo solicitante.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaOrdens`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_o = select(Ordem_Servico)
        result_ordem = db.execute(sql_o).scalars()
        if not result_ordem:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_o = []
        for o in result_ordem:
            lista_o.append(o.serialize())
        return jsonify(lista_o), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_ordem_itens', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaOrdemItens,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def get_ordem_itens():
    """
    **API — Get ordem itens**

    ### Endpoint:
    GET /get_ordem_itens

    ### Finalidade:
    Consulta os vínculos entre ordens de serviço e itens de manutenção.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaOrdemItens`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_oi = select(Ordem_Itens)
        result_ordem_itens = db.execute(sql_oi).scalars()
        if not result_ordem_itens:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_oi = []
        for oi in result_ordem_itens:
            lista_oi.append(oi.serialize())
        return jsonify(lista_oi), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_carros', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaCarros,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Carros"]
)
def get_carros():
    """
    **API — Get carros**

    ### Endpoint:
    GET /get_carros

    ### Finalidade:
    Consulta os modelos de carros cadastrados.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaCarros`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_cr = select(Carro_Modelo)
        result = db.execute(sql_cr).scalars()

        if not result:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        lista_carro = []

        for i in result:
            lista_carro.append(i.serialize())

        return jsonify(lista_carro), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_cargos', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaCargos,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Cargos"]
)
def get_cargos():
    """
    **API — Get cargos**

    ### Endpoint:
    GET /get_cargos

    ### Finalidade:
    Consulta os cargos cadastrados.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaCargos`.
    * **400 Bad Request:** `Mensagem`.
      - Valores não encontrados
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_cg = select(Cargo_Oficial)
        result_cargo = db.execute(sql_cg).scalars()

        if not result_cargo:
            return jsonify({'msg': "Valores não encontrados"}), 400

        lista_cg = []
        for cg in result_cargo:
            lista_cg.append(cg.serialize())

        return jsonify(lista_cg), 200
    except Exception as e:
        db.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500
    finally:
        db_session.close()


@app.route('/get_cargos_cadastro', methods=['GET'])
@spec.validate(
    resp=Response(
        HTTP_200=ListaCargos,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Cargos"]
)
def get_cargos_cadastro():
    """
    **API — Get cargos cadastro**

    ### Endpoint:
    GET /get_cargos_cadastro

    ### Finalidade:
    Consulta os cargos para preenchimento do formulário público de cadastro.

    ### Autenticação:
    Não exige token na versão atual.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaCargos`.
    * **400 Bad Request:** `Mensagem`.
      - Valores não encontrados
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_cg = select(Cargo_Oficial)
        result_cargo = db.execute(sql_cg).scalars()

        if not result_cargo:
            return jsonify({'msg': "Valores não encontrados"}), 400

        lista_cg = []
        for cg in result_cargo:
            lista_cg.append(cg.serialize())

        return jsonify(lista_cg), 200
    except Exception as e:
        db.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500
    finally:
        db_session.close()


@app.route('/get_categorias', methods=['GET'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=ListaCategorias,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Categorias"]
)
def get_categorias():
    """
    **API — Get categorias**

    ### Endpoint:
    GET /get_categorias

    ### Finalidade:
    Consulta as categorias dos itens de manutenção.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaCategorias`.
    * **400 Bad Request:** `Mensagem`.
      - Valores não encontrados
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    db = db_session()
    try:
        sql_cg = select(Categoria)
        result_categ = db.execute(sql_cg).scalars()

        if not result_categ:
            return jsonify({'msg': "Valores não encontrados"}), 400

        lista_cg = []
        for cg in result_categ:
            lista_cg.append(cg.serialize())

        return jsonify(lista_cg), 200
    except Exception as e:
        db.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/log_policial', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=PolicialResposta,
        HTTP_401=Mensagem,
    ),
    tags=["Policiais"]
)
def obter_policial():
    """
    **API — Obter policial**

    ### Endpoint:
    GET /log_policial

    ### Finalidade:
    Consulta os dados do policial identificado pelo token JWT.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `PolicialResposta`.
    * **401 Unauthorized:** `Mensagem`.
      - Policial não encontrada
      - Token não informado, inválido ou expirado.
    """
    var_id = int(get_jwt_identity())

    policial = db_session.get(Policial, var_id)

    if not policial:
        return jsonify({"msg": "Policial não encontrada"}), 401

    return jsonify(policial.serialize()), 200


@app.route('/get_falhas', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaFalhasViatura,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Falhas"]
)
def get_falhas():
    """
    **API — Get falhas**

    ### Endpoint:
    GET /get_falhas

    ### Finalidade:
    Consulta todas as falhas para administrador; para usuário comum, retorna falhas de viaturas que ele já inspecionou.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `ListaFalhasViatura`.
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    try:
        policial_id = int(get_jwt_identity())
        result_p = db_session.get(Policial, policial_id)

        if not result_p:
            return jsonify({'msg': "Acesso negado"}), 403

        falha_banco = select(Falha_Viatura)

        if result_p.papel != 'admin':
            viaturas_policial = select(Checklist_Turno.viatura_id).where(Checklist_Turno.policial_id == policial_id)

            falha_banco = falha_banco.where(Falha_Viatura.viatura_id.in_(viaturas_policial))

        result_falhas = db_session.execute(falha_banco).scalars().all()

        lista_f = []

        for i in result_falhas:
            lista_f.append(i.serialize())

        return jsonify(lista_f), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/login', methods=['POST'])
@spec.validate(
    body=Request(LoginEntrada),
    resp=Response(
        HTTP_201=LoginResposta,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Login"]
)
def login():
    """
    **API — Login**

    ### Endpoint:
    POST /login

    ### Finalidade:
    Valida e-mail e senha e gera token JWT com o ID do policial e o papel. A validade configurada é de 40 minutos.

    ### Autenticação:
    Não exige token na versão atual.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `email`: `str` (obrigatório).
    * `senha`: `str` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `LoginResposta`.
      - Policial Encontrado
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Policial não Encontrado
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json(silent=True)
    if not dados:
        return jsonify({"msg": "Dados não encontrados"}), 400

    email = dados.get('email')
    senha = dados.get('senha')

    if not email or not senha:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    try:
        sql_p = select(Policial).where(Policial.email == email)
        result_policia = db_session.execute(sql_p).scalars().first()

        if result_policia and result_policia.check_password_hash(senha):
            access_token = create_access_token(
                identity=str(result_policia.id_policial),

                additional_claims={
                    "papel": result_policia.papel
                }
            )
            return jsonify({
                'msg': "Policial Encontrado",
                "user": result_policia.serialize(),
                "access_token": access_token
            }), 201

        return jsonify({"msg": "Policial não Encontrado"}), 401
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_policial', methods=['POST'])
@spec.validate(
    body=Request(PolicialEntrada),
    resp=Response(
        HTTP_201=CadastroResposta,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def post_policial():
    """
    **API — Post policial**

    ### Endpoint:
    POST /post_policial

    ### Finalidade:
    Cadastra policial com matrícula gerada e senha protegida por hash. O papel depende do padrão do model; não é recebido pelo corpo. Rota pública na implementação atual.

    ### Autenticação:
    Não exige token na versão atual.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome`: `str` (obrigatório).
    * `email`: `str` (obrigatório).
    * `senha`: `str` (obrigatório).
    * `cargo_patente`: `int` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroResposta`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Credenciais invalidas
      - Este policial já existe
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    nome = dados.get('nome')
    email = dados.get('email')
    senha = dados.get('senha')
    cargo_patente = dados.get('cargo_patente')
    matricula = gerar_codigo('pm', 5)

    if not nome or not email or not senha or not cargo_patente or not matricula:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    sql_p = select(Policial).where(Policial.email == email)
    result_policia = db_session.execute(sql_p).scalar()

    if result_policia:
        return jsonify({'msg': "Este policial já existe"}), 400

    try:

        new_p = Policial(nome=nome, email=email, cargo_patente=int(cargo_patente), matricula=matricula)
        new_p.set_senha_hash(senha)
        db_session.add(new_p)
        db_session.commit()

        info = {
            "msg": "Policial criado com sucesso",
            "id": new_p.id_policial
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_viatura', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_201=CadastroResposta,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def post_viatura():
    """
    **API — Post viatura**

    ### Endpoint:
    POST /post_viatura

    ### Finalidade:
    Cadastra viatura com prefixo gerado e rejeita placa já cadastrada.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `placa`: `str` (obrigatório).
    * `ano`: `str` (obrigatório).
    * `km_atual`: `float` (obrigatório).
    * `modelo`: `int` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroResposta`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Credenciais invalidas
      - Esta viatura já existe
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    placa = dados.get('placa')
    ano = dados.get('ano')
    km_atual = dados.get('km_atual')
    prefixo = gerar_codigo('vtr', 4)
    modelo = dados.get('modelo')

    if not placa or not ano or not km_atual or not prefixo or not modelo:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    try:
        sql_p = select(Viatura).where(Viatura.placa == placa)
        result_viatura = db_session.execute(sql_p).scalar()

        if result_viatura:
            return jsonify({'msg': "Esta viatura já existe"}), 400

        new_v = Viatura(placa=placa, ano=ano, km_atual=km_atual, prefixo=prefixo, modelo_id=int(modelo))
        db_session.add(new_v)
        db_session.commit()

        info = {
            "msg": "Viatura criada com sucesso",
            "id": new_v.id_viatura
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_item', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(ItemEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_409=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def post_item():
    """
    **API — Post item**

    ### Endpoint:
    POST /post_item

    ### Finalidade:
    Cadastra item com categoria existente, valor positivo e finito, e verifica duplicidade de nome na categoria.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome_item`: `str` (obrigatório).
    * `descricao`: `str` (obrigatório).
    * `categoria_id`: `int` (obrigatório).
    * `valor_unitario`: `float` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroRespostaID`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Credenciais invalidas
      - Valor unitário inválido
      - Categoria não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **409 Conflict:** `Mensagem`.
      - Item já cadastrado nesta categoria
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    nome_item = dados.get('nome_item', '').strip()
    descricao = dados.get('descricao', '').strip()
    categoria_id = dados.get('categoria_id')
    valor_unitario = dados.get('valor_unitario')

    if not nome_item or not descricao or not categoria_id or valor_unitario is None:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    try:
        # Verifica o valor unitário
        valor_unitario = float(valor_unitario)

        if not isfinite(valor_unitario) or valor_unitario <= 0:
            return jsonify({'msg': "Valor unitário inválido"}), 400

        # Verifica se a categoria existe
        result_c = db_session.execute(
            select(Categoria).where(
                Categoria.id_categoria == categoria_id
            )
        ).scalar_one_or_none()

        if not result_c:
            return jsonify({'msg': 'Categoria não encontrada'}), 400

        # Verifica se o item já está cadastrado
        result_i = db_session.execute(
            select(Itens_Manutencao)
            .where(Itens_Manutencao.nome_item == nome_item, Itens_Manutencao.categoria_id == categoria_id)
        ).scalars().first()

        if result_i:
            return jsonify({'msg': 'Item já cadastrado nesta categoria'}), 409

        # Verifica se o valor unitário é válido
        if not isfinite(valor_unitario) or valor_unitario <= 0:
            return jsonify({'msg': 'Valor unitário inválido'}), 400

        new_p = Itens_Manutencao(nome_item=nome_item, descricao=descricao, categoria_id=int(categoria_id),
                                 valor_unitario=valor_unitario)
        db_session.add(new_p)
        db_session.commit()
        info = {
            "msg": "Item de manutenção criado com sucesso",
            "ID": new_p.id_item
        }

        return jsonify(info), 201

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_checklist', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(ChecklistEntrada),
    resp=Response(
        HTTP_201=ChecklistCadastroResposta,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def post_checklist():
    """
    **API — Post checklist**

    ### Endpoint:
    POST /post_checklist

    ### Finalidade:
    Registra inspeção usando o policial autenticado. Bloqueia policial e viatura, verifica quilometragem e ocupação. Define abertura ou fechamento pelo último registro da viatura; abertura com falhas torna-se impedida. Cadastra falhas e atualiza quilometragem e disponibilidade. O policial_id do corpo, exigido pelo schema anterior, não determina a identidade efetiva.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `viatura_id`: `int` (obrigatório).
    * `policial_id`: `int` (obrigatório).
    * `nivel_oleo`: `Literal['alto', 'medio', 'baixo']` (obrigatório).
    * `status_pneu`: `Literal['ok', 'intermediario', 'ruim']` (obrigatório).
    * `giroflex`: `Literal['ok', 'falta']` (obrigatório).
    * `sirene`: `Literal['ok', 'falta']` (obrigatório).
    * `radio`: `Literal['ok', 'falta']` (obrigatório).
    * `kit_emergencia`: `Literal['ok', 'falta']` (obrigatório).
    * `km_abertura`: `float` (obrigatório).
    * `relatorio_problema`: `Optional[str]` (opcional).

    ### Respostas (JSON):
    * **201 Created:** `ChecklistCadastroResposta`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Policial não encontrado
      - Viatura não encontrada
      - Quilometragem inválida
      - Viatura em utilização
      - Quilometragem inferior à da abertura
      - Viatura indisponível
      - O policial possui uma checklist em aberto
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400

    viatura_id = dados.get('viatura_id')
    policial_id = int(get_jwt_identity())
    nivel_oleo = dados.get('nivel_oleo')
    status_pneu = dados.get('status_pneu')
    giroflex = dados.get('giroflex')
    sirene = dados.get('sirene')
    radio = dados.get('radio')
    kit_emergencia = dados.get('kit_emergencia')
    km_abertura = float(dados.get('km_abertura'))
    relatorio_problema = dados.get('relatorio_problema') or 'nenhum'

    try:

        result_p = db_session.execute(
            select(Policial)
            .where(Policial.id_policial == policial_id)
            .with_for_update()).scalars().first()

        if not result_p:
            return jsonify({"msg": "Policial não encontrado"}), 400

        result_v = db_session.execute(
            select(Viatura)
            .where(Viatura.id_viatura == int(viatura_id))
            .with_for_update()).scalars().first()

        if not result_v:
            return jsonify({"msg": "Viatura não encontrada"}), 400

        if km_abertura < 0 or km_abertura < result_v.km_atual:
            return jsonify({"msg": "Quilometragem inválida"}), 400

        result_check = db_session.execute(
            select(Checklist_Turno)
            .where(Checklist_Turno.viatura_id == int(viatura_id))
            .order_by(Checklist_Turno.id_checklist.desc())).scalars().first()

        result_check_p = db_session.execute(
            select(Checklist_Turno)
            .where(Checklist_Turno.policial_id == policial_id)
            .order_by(Checklist_Turno.id_checklist.desc())).scalars().first()

        status_check = 'abertura'

        if result_check and result_check.status_check == 'abertura':
            if result_check.policial_id != policial_id:
                return jsonify({"msg": "Viatura em utilização"}), 400

            if km_abertura < result_check.km_abertura:
                return jsonify({"msg": "Quilometragem inferior à da abertura"}), 400

            status_check = 'fechamento'

        else:
            if result_v.status_atual != 'disponivel':
                return jsonify({"msg": "Viatura indisponível"}), 400

            if result_check_p and result_check_p.status_check == 'abertura':
                return jsonify({"msg": "O policial possui uma checklist em aberto"}), 400

        new_p = Checklist_Turno(
            viatura_id=viatura_id,
            policial_id=policial_id,
            nivel_oleo=nivel_oleo,
            status_pneu=status_pneu,
            giroflex=giroflex,
            sirene=sirene,
            radio=radio,
            kit_emergencia=kit_emergencia,
            km_abertura=km_abertura,
            relatorio_problema=relatorio_problema,
            status_check=status_check
        )

        db_session.add(new_p)
        db_session.flush()

        cadastrar_falhas(new_p, result_v)

        # Impede a abertura do turno quando a inspeção aponta falhas
        if status_check == 'abertura' and result_v.status_atual != 'disponivel':
            new_p.status_check = 'impedida'

        result_v.km_atual = km_abertura

        db_session.commit()

        info = {
            "msg": "Checklist criado com sucesso",
            "ID": new_p.id_checklist,
            "status_check": new_p.status_check
        }

        return jsonify(info), 201

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_ordem_servico', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(OrdemServicoEntrada),
    resp=Response(
        HTTP_201=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_409=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def post_ordem_servico():
    """
    **API — Post ordem servico**

    ### Endpoint:
    POST /post_ordem_servico

    ### Finalidade:
    Solicita uma ordem por falha pendente da viatura, registrada até a checklist selecionada, sem ordem ativa. Permite proprietário da checklist ou administrador. Retorna mensagem com a quantidade criada.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `viatura_id`: `int` (obrigatório).
    * `checklist_id`: `int` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `Mensagem`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Credenciais invalidas
      - Viatura não encontrada
      - Checklist inválida para a viatura
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
    * **409 Conflict:** `Mensagem`.
      - Nenhuma falha disponível para solicitação
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400

    viatura_id = dados.get('viatura_id')
    policial_id = int(get_jwt_identity())
    checklist_id = dados.get('checklist_id')

    if not viatura_id or not checklist_id:
        return jsonify({"msg": "Credenciais invalidas"}), 400

    try:
        result_v = db_session.execute(
            select(Viatura)
            .where(Viatura.id_viatura == int(viatura_id))
            .with_for_update()).scalars().first()

        if not result_v:
            return jsonify({"msg": "Viatura não encontrada"}), 400

        result_check = db_session.execute(
            select(Checklist_Turno)
            .where(Checklist_Turno.id_checklist == int(checklist_id),
                   Checklist_Turno.viatura_id == int(viatura_id))
            .with_for_update()).scalars().first()

        if not result_check:
            return jsonify({"msg": "Checklist inválida para a viatura"}), 400

        result_p = db_session.get(Policial, policial_id)

        if not result_p or (result_p.papel != 'admin' and result_check.policial_id != policial_id):
            return jsonify({'msg': "Acesso negado"}), 403

        result_falhas = db_session.execute(
            select(Falha_Viatura)
            .where(Falha_Viatura.viatura_id == viatura_id,
                   Falha_Viatura.checklist_id <= checklist_id,
                   Falha_Viatura.status_falha == 'pendente')
            .with_for_update()).scalars().all()

        result_ordem = db_session.execute(
            select(Ordem_Servico)
            .join(Falha_Viatura)
            .where(Falha_Viatura.viatura_id == viatura_id,
                   Ordem_Servico.status_os.in_(['solicitada', 'aceita', 'andamento']))
            .with_for_update()).scalars().all()

        falhas_cadastradas = []

        for i in result_ordem:
            falhas_cadastradas.append(i.falha_id)

        quantidade = 0

        for i in result_falhas:
            if i.id_falha not in falhas_cadastradas:
                new_p = Ordem_Servico(
                    falha_id=i.id_falha,
                    policial_id=policial_id,
                    status_os='solicitada',
                    custo_total=0
                )

                db_session.add(new_p)
                quantidade += 1

        if quantidade == 0:
            return jsonify({'msg': "Nenhuma falha disponível para solicitação"}), 409

        db_session.commit()

        return jsonify({"msg": f"{quantidade} ordem(ns) de serviço registrada(s) com sucesso!"}), 201

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


# @app.route('/post_ordem_itens', methods=['POST'])
# @jwt_required()
# @role_required("admin")
# @spec.validate(
#     body=Request(OrdemItensEntrada),
#     resp=Response(
#         HTTP_201=CadastroRespostaID,
#         HTTP_400=Mensagem,
#         HTTP_500=Mensagem,
#     ),
#     tags=["Ordens de Itens"]
# )
# def post_ordem_itens():
#     """
#     **API para Cadastro de Ordem de Itens**
#
#     ### Endpoint:
#     POST /post_ordem_itens
#
#     ### Parâmetros de Entrada (JSON):
#     ```json
#     {
#         "os_id": "inteiro (obrigatório) - ID da ordem de serviço",
#         "item_id": "inteiro (obrigatório) - ID do item"
#     }
#     ```
#
#     ### Respostas (JSON):
#     * **201 Created:** Operação realizada com sucesso.
#       ```json
#       {
#           "msg": "Ordem de itens criado com sucesso",
#           "ID": 1
#       }
#       ```
#     * **400 Bad Request:** Requisição inválida ou registro não encontrado.
#       ```json
#       {
#           "msg": "Dados não encontrados"
#       }
#       ```
#       ```json
#       {
#           "msg": "Credenciais invalidas"
#       }
#       ```
#     * **500 Internal Server Error:** Falha operacional.
#       ```json
#       {
#           "msg": "[Descricao do Erro]"
#       }
#       ```
#     """
#     dados = request.get_json()
#     if not dados:
#         return jsonify({'msg': "Dados não encontrados"}), 400
#     os_id = dados.get('os_id')
#     item_id = dados.get('item_id')
#
#     if not os_id or not item_id:
#         return jsonify({'msg': "Credenciais invalidas"}), 400
#
#     sql_oi = select(Ordem_Itens).where(Ordem_Itens.os_id == os_id)
#     result_oi = db_session.execute(sql_oi).scalar()
#
#     if result_oi:
#         return jsonify({"msg": "Lista já atribuida"}), 500
#
#     try:
#
#         new_p = Ordem_Itens(os_id=os_id, item_id=item_id)
#         db_session.add(new_p)
#         db_session.commit()
#
#         info = {
#             "msg": "Ordem de itens criado com sucesso",
#             "ID": new_p.id_lista
#         }
#
#         return jsonify(info), 201
#     except Exception as e:
#         db_session.rollback()
#         print(f'Error: {e}')
#         return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_cargo', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(CargoEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Cargos"]
)
def post_cargo():
    """
    **API — Post cargo**

    ### Endpoint:
    POST /post_cargo

    ### Finalidade:
    Cadastra cargo oficial com nome e categoria.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome_cargo`: `str` (obrigatório).
    * `categoria`: `str` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroRespostaID`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({"msg": "Credenciais invalidas"}), 400
    nome_cargo = dados.get('nome_cargo')
    categoria = dados.get('categoria')

    if not nome_cargo or not categoria:
        return jsonify({"msg": "Credenciais invalidas"}), 400

    try:
        new_c = Cargo_Oficial(nome_cargo=nome_cargo, categoria=categoria)
        db_session.add(new_c)
        db_session.commit()

        info = {
            "msg": "Cargo criado com sucesso",
            "ID": new_c.id_cargo
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_modelo', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(CarroEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Carros"]
)
def post_modelo():
    """
    **API — Post modelo**

    ### Endpoint:
    POST /post_modelo

    ### Finalidade:
    Cadastra modelo e marca de carro.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `modelo`: `str` (obrigatório).
    * `marca`: `str` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroRespostaID`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({"msg": "Credenciais invalidas"}), 400
    modelo = dados.get('modelo')
    marca = dados.get('marca')

    if not modelo or not marca:
        return jsonify({"msg": "Credenciais invalidas"}), 400

    try:
        new_m = Carro_Modelo(modelo=modelo, marca=marca)
        db_session.add(new_m)
        db_session.commit()

        info = {
            "msg": "Modelo de carro criado com sucesso",
            "ID": new_m.id_carro
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_categoria', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(CategoriaEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Categorias"]
)
def post_categoria():
    """
    **API — Post categoria**

    ### Endpoint:
    POST /post_categoria

    ### Finalidade:
    Cadastra categoria de manutenção usando nome_categ.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome_categ`: `str` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `CadastroRespostaID`.
    * **400 Bad Request:** `Mensagem`.
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({"msg": "Credenciais invalidas"}), 400
    nome_categ = dados.get('nome_categ')

    if not nome_categ:
        return jsonify({"msg": "Credenciais invalidas"}), 400

    try:
        new_c = Categoria(nome_categoria=nome_categ)
        db_session.add(new_c)
        db_session.commit()

        info = {
            "msg": "Categoria criado com sucesso",
            "ID": new_c.id_categoria
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_falha', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(FalhaViaturaEntrada),
    resp=Response(
        HTTP_201=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_409=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Falhas"]
)
def post_falha():
    """
    **API — Post falha**

    ### Endpoint:
    POST /post_falha

    ### Finalidade:
    Reprocessa a última checklist da viatura para cadastrar novas falhas. Exige proprietário ou administrador. Rejeita inspeção anterior a reparo já concluído e ausência de novas falhas.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `checklist_id`: `int` (obrigatório).

    ### Respostas (JSON):
    * **201 Created:** `Mensagem`.
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Checklist não encontrada
      - Viatura não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
    * **409 Conflict:** `Mensagem`.
      - Utilize a última checklist da viatura
      - Já houve reparo após esta inspeção
      - Nenhuma nova falha para cadastrar
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400

    checklist_id = dados.get('checklist_id')
    policial_id = int(get_jwt_identity())

    try:
        result_check = db_session.get(Checklist_Turno, int(checklist_id))
        result_p = db_session.get(Policial, policial_id)

        if not result_check:
            return jsonify({'msg': "Checklist não encontrada"}), 400

        if not result_p or (result_p.papel != 'admin' and result_check.policial_id != policial_id):
            return jsonify({'msg': "Acesso negado"}), 403

        result_v = db_session.execute(
            select(Viatura)
            .where(Viatura.id_viatura == result_check.viatura_id)
            .with_for_update()).scalars().first()

        if not result_v:
            return jsonify({'msg': "Viatura não encontrada"}), 400

        ultima_check = db_session.execute(
            select(Checklist_Turno)
            .where(Checklist_Turno.viatura_id == result_v.id_viatura)
            .order_by(Checklist_Turno.id_checklist.desc())
            .with_for_update()).scalars().first()

        if not ultima_check or ultima_check.id_checklist != int(checklist_id):
            return jsonify({'msg': "Utilize a última checklist da viatura"}), 409

        result_ordem = db_session.execute(
            select(Ordem_Servico).join(Falha_Viatura)
            .where(Falha_Viatura.viatura_id == result_v.id_viatura,
                   Ordem_Servico.status_os == 'concluida',
                   Ordem_Servico.data_fechamento >= ultima_check.data_hora
                   ).with_for_update()).scalars().first()

        if result_ordem:
            return jsonify({'msg': "Já houve reparo após esta inspeção"}), 409

        quantidade = cadastrar_falhas(ultima_check, result_v)

        if not quantidade:
            return jsonify({'msg': "Nenhuma nova falha para cadastrar"}), 409

        db_session.commit()

        return jsonify({'msg': f'{quantidade} falha(s) cadastrada(s) com sucesso!'}), 201

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_policial/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(PolicialAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def put_policial(var_id):
    """
    **API — Put policial**

    ### Endpoint:
    PUT /put_policial/{var_id}

    ### Finalidade:
    Atualiza nome, e-mail e cargo do policial.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `nome`: `str` (obrigatório).
    * `email`: `str` (obrigatório).
    * `cargo_patente`: `int` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Policial atualizado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Policial não encontrado
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    editar = select(Policial).where(Policial.id_policial == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Policial não encontrado"}), 400

    if request.method == 'PUT':
        dados = request.get_json()
        nome = dados.get('nome')
        email = dados.get('email')
        cargo_patente = dados.get('cargo_patente')

        if not nome or not email or not cargo_patente:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.nome = nome
            result.email = email
            result.cargo_patente = int(cargo_patente)
            db_session.commit()
            return jsonify({"msg": "Policial atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_viatura/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def put_viatura(var_id):
    """
    **API — Put viatura**

    ### Endpoint:
    PUT /put_viatura/{var_id}

    ### Finalidade:
    Atualiza placa, ano, quilometragem e modelo da viatura. A versão recebida ainda não impede alteração durante turno aberto.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `placa`: `str` (obrigatório).
    * `ano`: `str` (obrigatório).
    * `km_atual`: `float` (obrigatório).
    * `modelo`: `int` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Viatura atualizado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Viatura não encontrado
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    editar = select(Viatura).where(Viatura.id_viatura == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Viatura não encontrado"}), 400

    if request.method == 'PUT':
        dados = request.get_json()
        placa = dados.get('placa')
        ano = dados.get('ano')
        km_atual = dados.get('km_atual')
        modelo = dados.get('modelo')

        if not placa or not ano or not km_atual or not modelo:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.placa = placa
            result.ano = ano
            result.km_atual = km_atual
            result.modelo_id = modelo
            db_session.commit()
            return jsonify({"msg": "Viatura atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_item/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(ItemAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def put_item(var_id):
    """
    **API — Put item**

    ### Endpoint:
    PUT /put_item/{var_id}

    ### Finalidade:
    Atualiza nome, descrição, categoria e valor unitário. O JSON usa categoria_falha, que é gravada em categoria_id.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `nome_item`: `str` (obrigatório).
    * `descricao`: `str` (obrigatório).
    * `categoria_falha`: `int` (obrigatório).
    * `valor_unitario`: `float` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Item de manutenção atualizado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Itens de manutenção não encontrados
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    editar = select(Itens_Manutencao).where(Itens_Manutencao.id_item == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Itens de manutenção não encontrados"}), 400

    if request.method == 'PUT':
        dados = request.get_json()
        nome_item = dados.get('nome_item')
        descricao = dados.get('descricao')
        categoria_falha = dados.get('categoria_falha')
        valor_unitario = dados.get('valor_unitario')

        if not nome_item or not descricao or not categoria_falha or not valor_unitario:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.nome_item = nome_item
            result.descricao = descricao
            result.categoria_id = categoria_falha
            result.valor_unitario = valor_unitario
            db_session.commit()
            return jsonify({"msg": "Item de manutenção atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_checklist_turno/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(ChecklistAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def put_checklist_turno(var_id):
    """
    **API — Put checklist turno**

    ### Endpoint:
    PUT /put_checklist_turno/{var_id}

    ### Finalidade:
    Rota legada de edição de inspeção. Exige administrador e proprietário do registro; tenta verificar ordens associadas por um atributo antigo Ordem_Servico.checklist_id. Incompatível com o relacionamento atual via Falha_Viatura; não utilizar até revisão.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `viatura_id`: `int` (obrigatório).
    * `policial_id`: `int` (obrigatório).
    * `nivel_oleo`: `Literal['alto', 'medio', 'baixo']` (obrigatório).
    * `status_pneu`: `Literal['ok', 'intermediario', 'ruim']` (obrigatório).
    * `giroflex`: `Literal['ok', 'falta']` (obrigatório).
    * `sirene`: `Literal['ok', 'falta']` (obrigatório).
    * `radio`: `Literal['ok', 'falta']` (obrigatório).
    * `kit_emergencia`: `Literal['ok', 'falta']` (obrigatório).
    * `km_abertura`: `float` (obrigatório).
    * `relatorio_problema`: `str` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Checklist atualizado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Checklist não encontrados
      - Não é possível editar uma checklist que possui ordens de serviço
      - Credenciais invalidas
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    editar = select(Checklist_Turno).where(Checklist_Turno.id_checklist == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Checklist não encontrados"}), 400

    policial_id = int(get_jwt_identity())

    if result.policial_id != policial_id:
        return jsonify({"msg": "Acesso negado"}), 403

    ordem_banco = select(Ordem_Servico).where(Ordem_Servico.checklist_id == int(var_id)).with_for_update()

    result_ordem = db_session.execute(ordem_banco).scalars().first()

    if result_ordem:
        return jsonify({
            "msg": "Não é possível editar uma checklist que possui ordens de serviço"
        }), 400

    if request.method == 'PUT':
        dados = request.get_json()

        nivel_oleo = dados.get('nivel_oleo')
        status_pneu = dados.get('status_pneu')
        giroflex = dados.get('giroflex')
        sirene = dados.get('sirene')
        radio = dados.get('radio')
        kit_emergencia = dados.get('kit_emergencia')
        km_abertura = dados.get('km_abertura')
        relatorio_problema = dados.get('relatorio_problema')

        if not nivel_oleo or not status_pneu or not giroflex or not sirene or not radio or not kit_emergencia or not km_abertura or not relatorio_problema:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.nivel_oleo = nivel_oleo
            result.status_pneu = status_pneu
            result.giroflex = giroflex
            result.sirene = sirene
            result.radio = radio
            result.kit_emergencia = kit_emergencia
            result.km_abertura = km_abertura
            result.relatorio_problema = relatorio_problema

            db_session.commit()
            return jsonify({"msg": "Checklist atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_ordem_servico/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(OrdemServicoAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def put_ordem_servico(var_id):
    """
    **API — Put ordem servico**

    ### Endpoint:
    PUT /put_ordem_servico/{var_id}

    ### Finalidade:
    Altera a ordem de solicitada para aceita ou cancelada; de aceita para andamento; de andamento para concluida. Cancelamento exige motivo; andamento exige IDs de itens válidos e distintos e soma seus custos. Conclusão resolve a falha. A versão recebida ainda não recalcula a disponibilidade após a conclusão nem bloqueia o início durante turno aberto.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `status_os`: `Literal['aceita', 'andamento', 'concluida', 'cancelada']` (obrigatório).
    * `itens`: `list[int]` (opcional).
    * `motivo_cancelamento`: `Optional[str]` (opcional).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Ordem de serviço atualizada com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Ordem de serviço não encontrada
      - Ordem ou viatura não encontrada
      - Falha não encontrada
      - A ordem não está solicitada
      - Informe o motivo do cancelamento
      - A ordem precisa ser aceita
      - Selecione os itens de manutenção
      - Itens inválidos ou duplicados
      - Status inválido
      - A ordem não está em andamento
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400

    status_os = dados.get('status_os')
    itens = dados.get('itens', [])
    motivo_cancelamento = dados.get('motivo_cancelamento')

    try:
        # Localiza a viatura relacionada à ordem
        id_v = db_session.execute(
            select(Falha_Viatura.viatura_id)
            .join(Ordem_Servico)
            .where(Ordem_Servico.id_ordem == int(var_id))).scalar_one_or_none()

        if id_v is None:
            return jsonify({"msg": "Ordem de serviço não encontrada"}), 400

        # Bloqueia a viatura durante a atualização
        result_v = db_session.execute(
            select(Viatura)
            .where(Viatura.id_viatura == id_v)
            .with_for_update()).scalars().first()

        print('res', result_v.serialize())

        # Consulta a ordem de serviço
        result = db_session.execute(
            select(Ordem_Servico)
            .where(Ordem_Servico.id_ordem == int(var_id))
            .with_for_update()).scalars().first()

        if not result or not result_v:
            return jsonify({"msg": "Ordem ou viatura não encontrada"}), 400

        # Recupera a falha relacionada à ordem
        result_f = db_session.execute(
            select(Falha_Viatura)
            .where(Falha_Viatura.id_falha == result.falha_id)
            .with_for_update()).scalars().first()

        if not result_f:
            return jsonify({"msg": "Falha não encontrada"}), 400

        if status_os == 'aceita':
            # Verifica se a ordem aguarda autorização
            if result.status_os != 'solicitada':
                return jsonify({"msg": "A ordem não está solicitada"}), 400

            # Autoriza a manutenção
            result.status_os = 'aceita'
            result_f.status_falha = 'manutencao'
            result_v.status_atual = 'oficina'

        elif status_os == 'cancelada':
            # Verifica se a ordem pode ser cancelada
            if result.status_os != 'solicitada':
                return jsonify({"msg": "A ordem não está solicitada"}), 400

            if not motivo_cancelamento or not motivo_cancelamento.strip():
                return jsonify({"msg": "Informe o motivo do cancelamento"}), 400

            # Cancela a ordem sem resolver a falha
            result.status_os = 'cancelada'
            result.motivo_cancelamento = motivo_cancelamento
            result.data_fechamento = datetime.now()
            result_f.status_falha = 'pendente'

        elif status_os == 'andamento':
            # Verifica se a ordem foi autorizada
            if result.status_os != 'aceita':
                return jsonify({"msg": "A ordem precisa ser aceita"}), 400

            if not itens:
                return jsonify({"msg": "Selecione os itens de manutenção"}), 400

            # Consulta os itens selecionados
            itens_banco = select(Itens_Manutencao).where(
                Itens_Manutencao.id_item.in_(itens)
            )

            result_itens = db_session.execute(itens_banco).scalars().all()

            if len(result_itens) != len(itens):
                return jsonify({"msg": "Itens inválidos ou duplicados"}), 400

            custo_total = 0

            # Cadastra os itens e soma seus valores
            for i in result_itens:
                new_p = Ordem_Itens(
                    os_id=result.id_ordem,
                    item_id=i.id_item
                )

                db_session.add(new_p)
                custo_total += i.valor_unitario

            # Atualiza o custo e o andamento
            result.custo_total = custo_total
            result.status_os = 'andamento'

        elif status_os == 'concluida':
            # Verifica se a manutenção foi iniciada
            if result.status_os != 'andamento':
                return jsonify({"msg": "A ordem não está em andamento"}), 400

            # Finaliza a ordem de serviço
            result.status_os = 'concluida'
            result.data_fechamento = datetime.now()

            # Resolve a falha relacionada
            result_f.status_falha = 'resolvida'

        else:
            return jsonify({"msg": "Status inválido"}), 400

        # Verifica se a viatura está na oficina
        if result_v.status_atual == 'oficina':

            # Consulta todas as ordens de serviço da viatura
            sql_consulta = (
                select(Ordem_Servico)
                .join(Falha_Viatura, Ordem_Servico.falha_id == Falha_Viatura.id_falha)
                .where(Falha_Viatura.viatura_id == result_v.id_viatura)
            )

            result_con = db_session.execute(sql_consulta).scalars().all()

            # Verifica se todas as ordens foram concluídas
            finalizado = True

            for item in result_con:
                if item.status_os != 'concluida':
                    finalizado = False
                    break

            # Libera a viatura caso todas as ordens estejam concluídas
            if finalizado:
                result_v.status_atual = 'disponivel'

        db_session.commit()

        return jsonify({
            "msg": "Ordem de serviço atualizada com sucesso!"
        }), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_ordem_itens/<var_id>', methods=['PUT'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def put_ordem_itens(var_id):
    """
    **API — Put ordem itens**

    ### Endpoint:
    PUT /put_ordem_itens/{var_id}

    ### Finalidade:
    Rota legada que tenta concluir um item individualmente (status_item=concluido). Usa campos removidos do model atual; não utilizar. A conclusão atual é feita em put_ordem_servico.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    * `status_item`: string — concluido (contrato legado sem schema de entrada).

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Ordem de itens atualizado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Dados não encontrados
      - Status inválido
      - Ordem de itens não encontrados
      - Ordem de serviço não encontrada
      - Viatura não encontrada
      - A ordem não está em andamento
      - Este item já foi concluído
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()

    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400

    status_item = dados.get('status_item')

    if status_item != 'concluido':
        return jsonify({'msg': "Status inválido"}), 400

    if request.method == 'PUT':
        try:
            editar = select(Ordem_Itens).where(Ordem_Itens.id_os_item == int(var_id))

            result = db_session.execute(editar).scalars().first()

            if not result:
                return jsonify({"msg": "Ordem de itens não encontrados"}), 400

            ordem_banco = select(Ordem_Servico).where(Ordem_Servico.id_ordem == result.os_id)

            result_ordem = db_session.execute(
                ordem_banco
            ).scalars().first()

            if not result_ordem:
                return jsonify({"msg": "Ordem de serviço não encontrada"}), 400

            viatura = select(Viatura).where(
                Viatura.id_viatura == result_ordem.viatura_id
            ).with_for_update().execution_options(populate_existing=True)

            result_v = db_session.execute(viatura).scalars().first()

            if not result_v:
                return jsonify({"msg": "Viatura não encontrada"}), 400

            result_ordem = db_session.execute(
                ordem_banco.with_for_update().execution_options(
                    populate_existing=True
                )
            ).scalars().first()

            result = db_session.execute(
                editar.with_for_update().execution_options(populate_existing=True)
            ).scalars().first()

            if not result_ordem or result_ordem.status_os != 'andamento':
                return jsonify({"msg": "A ordem não está em andamento"}), 400

            if not result or result.status_item == 'concluido':
                return jsonify({"msg": "Este item já foi concluído"}), 400

            result.status_item = 'concluido'

            db_session.flush()

            sql_i = select(Ordem_Itens).where(
                Ordem_Itens.os_id == result_ordem.id_ordem
            ).with_for_update().execution_options(populate_existing=True)

            lista_itens = db_session.execute(
                sql_i
            ).scalars().all()

            todos_concluidos = True

            for i in lista_itens:
                if i.status_item != 'concluido':
                    todos_concluidos = False
                    break

            if todos_concluidos:

                result_ordem.status_os = 'concluida'
                result_ordem.data_fechamento = datetime.now()

                db_session.flush()

                ordem_banco = select(Ordem_Servico).where(
                    Ordem_Servico.viatura_id == result_ordem.viatura_id
                ).with_for_update().execution_options(
                    populate_existing=True
                )

                lista_ordens = db_session.execute(
                    ordem_banco
                ).scalars().all()

                problemas = []
                problemas_concluidos = []
                em_oficina = False

                for i in lista_ordens:

                    problema = (i.checklist_id, i.problema)

                    if problema not in problemas:
                        problemas.append(problema)

                    if i.status_os == 'concluida':
                        problemas_concluidos.append(problema)

                    if i.status_os in ['aceita', 'andamento']:
                        em_oficina = True

                todas_ordens = True

                for problema in problemas:
                    if problema not in problemas_concluidos:
                        todas_ordens = False
                        break

                for i in lista_ordens:
                    if i.status_os in ['solicitada', 'aceita', 'andamento']:
                        todas_ordens = False
                        break

                checklist_banco = select(Checklist_Turno).where(
                    Checklist_Turno.viatura_id == result_ordem.viatura_id
                ).order_by(
                    Checklist_Turno.id_checklist.desc()
                ).with_for_update()

                result_check = db_session.execute(
                    checklist_banco
                ).scalars().first()

                if result_check:

                    problemas_atuais = []

                    if result_check.nivel_oleo != 'alto':
                        problemas_atuais.append('nivel_oleo')

                    if result_check.status_pneu != 'ok':
                        problemas_atuais.append('status_pneu')

                    if result_check.giroflex == 'falta':
                        problemas_atuais.append('giroflex')

                    if result_check.sirene == 'falta':
                        problemas_atuais.append('sirene')

                    if result_check.radio == 'falta':
                        problemas_atuais.append('radio')

                    if result_check.kit_emergencia == 'falta':
                        problemas_atuais.append('kit_emergencia')

                    if (result_check.relatorio_problema or '').strip().lower() not in ['', 'nenhum']:
                        problemas_atuais.append('relatorio_problema')

                    for problema in problemas_atuais:

                        if (result_check.id_checklist, problema) not in problemas_concluidos:
                            todas_ordens = False

                if em_oficina:
                    result_v.status_atual = 'oficina'

                elif todas_ordens:
                    result_v.status_atual = 'disponivel'

                else:
                    result_v.status_atual = 'alerta'

            db_session.commit()

            return jsonify({
                "msg": "Ordem de itens atualizado com sucesso!"
            }), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_policial/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def delete_policial(var_id):
    """
    **API — Delete policial**

    ### Endpoint:
    DELETE /delete_policial/{var_id}

    ### Finalidade:
    Remove o policial pelo ID, sujeito às restrições do banco.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Policial deletado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Policial não encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    sql_p = select(Policial).where(Policial.id_policial == int(var_id))
    result = db_session.execute(sql_p).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Policial não encontrado"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Policial deletado com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_viatura/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def delete_viatura(var_id):
    """
    **API — Delete viatura**

    ### Endpoint:
    DELETE /delete_viatura/{var_id}

    ### Finalidade:
    Remove a viatura pelo ID, sujeito às restrições do banco.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Viatura deletada com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Viatura não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    delete = select(Viatura).where(Viatura.id_viatura == int(var_id))
    result = db_session.execute(delete).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Viatura não encontrada"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Viatura deletada com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_item/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def delete_item(var_id):
    """
    **API — Delete item**

    ### Endpoint:
    DELETE /delete_item/{var_id}

    ### Finalidade:
    Remove o item de manutenção pelo ID, sujeito às restrições do banco.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Itens_Manutencao deletado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Itens_Manutencao não encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    delete = select(Itens_Manutencao).where(Itens_Manutencao.id_item == int(var_id))
    result = db_session.execute(delete).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Itens_Manutencao não encontrado"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Itens_Manutencao deletado com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_checklist/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def delete_checklist(var_id):
    """
    **API — Delete checklist**

    ### Endpoint:
    DELETE /delete_checklist/{var_id}

    ### Finalidade:
    Remove a checklist pelo ID. Não verifica turno aberto; pode comprometer o histórico e a disponibilidade. Revisão recomendada.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Checklist deletado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Checklist não encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    delete = select(Checklist_Turno).where(Checklist_Turno.id_checklist == int(var_id))
    result = db_session.execute(delete).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Checklist não encontrado"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Checklist deletado com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_ordem_servico/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def delete_ordem_servico(var_id):
    """
    **API — Delete ordem servico**

    ### Endpoint:
    DELETE /delete_ordem_servico/{var_id}

    ### Finalidade:
    Remove a ordem pelo ID. Não recalcula falha ou viatura; revisão recomendada.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Ordem de serviço deletada com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Ordem de serviço não encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    delete = select(Ordem_Servico).where(Ordem_Servico.id_ordem == int(var_id))
    result = db_session.execute(delete).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Ordem de serviço não encontrada"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Ordem de serviço deletada com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_ordem_itens/<var_id>', methods=['DELETE'])
@jwt_required()
@role_required("admin")
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def delete_ordem_itens(var_id):
    """
    **API — Delete ordem itens**

    ### Endpoint:
    DELETE /delete_ordem_itens/{var_id}

    ### Finalidade:
    Rota legada que tenta excluir vínculo pelo atributo id_lista, enquanto o model anterior consolidado utiliza id_os_item. Não utilizar até revisão.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    * `var_id`: inteiro — identificador utilizado pela rota.

    ### Parâmetros de Entrada (JSON):
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** `Mensagem`.
      - Ordens de itens deletado com sucesso!
    * **400 Bad Request:** `Mensagem`.
      - Ordens de itens não encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    delete = select(Ordem_Itens).where(Ordem_Itens.id_lista == int(var_id))
    result = db_session.execute(delete).scalar_one_or_none()
    if not result:
        return jsonify({"msg": "Ordens de itens não encontrado"}), 400

    try:
        db_session.delete(result)
        db_session.commit()
        return jsonify({"msg": "Ordens de itens deletado com sucesso!"}), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/pesquisar_policial', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(PesquisaPolicial),
    resp=Response(
        HTTP_200=ListaPoliciais,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def pesquisar_policial():
    """
    **API — Pesquisar policial**

    ### Endpoint:
    POST /pesquisar_policial

    ### Finalidade:
    Pesquisa policiais por trecho do nome; pode retornar lista vazia.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome`: `str` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `ListaPoliciais`.
    * **400 Bad Request:** `Mensagem`.
      - Nenhum policial encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    nome = dados.get('nome')
    if not nome:
        return jsonify({"msg": "Nenhum policial encontrado"}), 400
    try:
        busca = select(Policial).where(Policial.nome.ilike(f'%{nome}%'))
        rastreio = db_session.execute(busca).scalars()
        lista_p = []
        for p in rastreio:
            lista_p.append(p.serialize())
        return jsonify(lista_p), 200
    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/pesquisar_viatura', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(PesquisaViatura),
    resp=Response(
        HTTP_200=ListaViaturas,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def pesquisar_viatura():
    """
    **API — Pesquisar viatura**

    ### Endpoint:
    POST /pesquisar_viatura

    ### Finalidade:
    Pesquisa viaturas por trecho do prefixo, normalizando o início VTR-; pode retornar lista vazia.

    ### Autenticação:
    JWT obrigatório.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `prefixo`: `str` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `ListaViaturas`.
    * **400 Bad Request:** `Mensagem`.
      - Prefixo não encontrado
      - Nenhuma viatura encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    prefixo = dados.get('prefixo')
    if not prefixo:
        return jsonify({"msg": "Prefixo não encontrado"}), 400

    prefixo = prefixo.strip().upper()

    if not prefixo.startswith('VTR-'):
        prefixo = "VTR-" + prefixo

    db = db_session()
    try:
        busca = select(Viatura).where(Viatura.prefixo.ilike(f'%{prefixo}%'))
        rastreio = db.execute(busca).scalars()
        if not rastreio:
            return jsonify({"msg": "Nenhuma viatura encontrada"}), 400

        lista = []
        for r in rastreio:
            lista.append(r.serialize())

        return jsonify(lista), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/pesquisar_itens', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(PesquisaItem),
    resp=Response(
        HTTP_200=ListaItens,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def pesquisar_itens():
    """
    **API — Pesquisar itens**

    ### Endpoint:
    POST /pesquisar_itens

    ### Finalidade:
    Pesquisa itens de manutenção por trecho do nome; pode retornar lista vazia.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `nome_item`: `str` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `ListaItens`.
    * **400 Bad Request:** `Mensagem`.
      - Nenhum item encontrado
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    item_nome = dados.get('nome_item')

    if not item_nome:
        return jsonify({"msg": "Nenhum item encontrado"}), 400

    try:
        busca = select(Itens_Manutencao).where(Itens_Manutencao.nome_item.ilike(f'%{item_nome}%'))

        rastreio = db_session.execute(busca).scalars()
        lista = []
        for i in rastreio:
            lista.append(i.serialize())

        db_session.commit()
        return jsonify(lista), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/pesquisar_check', methods=['POST'])
@jwt_required()
@role_required("admin")
@spec.validate(
    body=Request(PesquisaViatura),
    resp=Response(
        HTTP_200=ListaChecklists,
        HTTP_400=Mensagem,
        HTTP_401=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def pesquisar_check():
    """
    **API — Pesquisar check**

    ### Endpoint:
    POST /pesquisar_check

    ### Finalidade:
    Pesquisa checklists pelo prefixo da viatura; pode retornar lista vazia.

    ### Autenticação:
    JWT obrigatório e papel admin.

    ### Parâmetros de Path:
    Não possui.

    ### Parâmetros de Entrada (JSON):
    * `prefixo`: `str` (obrigatório).

    ### Respostas (JSON):
    * **200 OK:** `ListaChecklists`.
    * **400 Bad Request:** `Mensagem`.
      - Nenhuma checklist encontrada
    * **401 Unauthorized:** `Mensagem`.
      - Token não informado, inválido ou expirado.
    * **403 Forbidden:** `Mensagem`.
      - Acesso negado.
    * **500 Internal Server Error:** `Mensagem`.
      - Erro interno do servidor
    """
    dados = request.get_json()
    check_l = dados.get('prefixo')

    if not check_l:
        return jsonify({"msg": "Nenhuma checklist encontrada"}), 400

    check_l = check_l.strip().upper()

    if not check_l.startswith('VTR-'):
        check_l = "VTR-" + check_l

    try:
        busca = select(Checklist_Turno).where(
            Checklist_Turno.viatura.has(Viatura.prefixo.ilike(f'%{check_l}%'))
        )

        rastreio = db_session.execute(busca).scalars()
        lista = []
        for i in rastreio:
            lista.append(i.serialize())

        db_session.commit()
        return jsonify(lista), 200

    except Exception as e:
        print(f'Error: {e}')
        db_session.rollback()
        return jsonify({'msg': "Erro interno do servidor"}), 500


def enumerar_rota(s=None):
    if s == None:
        porta = 5000 + random.randint(5, 7)
        return porta
    else:
        return 5006


spec.register(app)

if __name__ == '__main__':
    inicializar_admin()
    app.run(debug=True, port=enumerar_rota(1), host='0.0.0.0')
