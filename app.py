from flask import Flask, jsonify, request
from sqlalchemy import select, exc, func, desc
from models import Policial, db_session, Viatura, Checklist_Turno, Itens_Manutencao, Ordem_Itens, \
    Ordem_Servico, Carro_Modelo, Cargo_Oficial, Categoria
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


@app.route('/get_policiais', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaPoliciais,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def get_policiais():
    """
    **API para Consulta de Policiais**

    ### Endpoint:
    GET /get_policiais

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_policial": 1,
              "nome": "string",
              "email": "string",
              "cargo_patente": "string",
              "matricula": "string",
              "papel": "usuario"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha no objeto policial. O campo foi omitido do exemplo por segurança; remova-o do retorno real antes de validar a resposta.

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def get_viaturas():
    """
    **API para Consulta de Viaturas**

    ### Endpoint:
    GET /get_viaturas

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_viatura": 1,
              "placa": "string",
              "ano": "string",
              "km_atual": 100.0,
              "prefixo": "string",
              "modelo": "string",
              "status_atual": "disponivel"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
    """
    db = db_session()
    try:
        sql_v = select(Viatura)
        result_viatura = db.execute(sql_v).scalars()
        print('asd', result_viatura)
        if not result_viatura:
            return jsonify({'msg': "Credenciais invalidas"}), 400
        lista_v = []
        for v in result_viatura:
            lista_v.append(v.serialize())
        return jsonify(lista_v), 200
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/get_count_viatura/<string:var_status>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ContagemViatura,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def get_count_viatura(var_status):
    """
    **API para Contagem de Viaturas por Status**

    ### Endpoint:
    GET /get_count_viatura/{var_status}

    ### Parâmetros de Path:
    * `var_status`: string (obrigatório) - Status da viatura.
        * disponivel
        * oficina
        * alerta

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Quantidade de viaturas com o status informado.
      ```json
      10
      ```

    * **400 Bad Request:** Resultado nulo da consulta.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```

    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "Erro interno do servidor"
      }
      ```

    Observação: caso não existam viaturas com o status
    informado, a contagem retorna zero.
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
@spec.validate(
    resp=Response(
        HTTP_200=ListaFalhas,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def get_count_falhas():
    """
    **API para Contagem dos Principais Motivos de Falhas**

    ### Endpoint:
    GET /get_count_falhas

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista de categorias com a quantidade
      e o percentual de itens em manutenções corretivas.

    * **401 Unauthorized:** Token inválido ou ausente.

    * **403 Forbidden:** Usuário sem permissão.

    * **500 Internal Server Error:** Erro interno do servidor.

    Caso não existam registros, retorna uma lista vazia.
    """

    db = db_session()

    try:
        falhas_banco = (
            select(
                Categoria.nome_categoria,
                func.count(Ordem_Itens.id_lista)
            )
            .select_from(Ordem_Itens)
            .join(
                Ordem_Servico,
                Ordem_Itens.os_id == Ordem_Servico.id_ordem
            )
            .join(
                Itens_Manutencao,
                Ordem_Itens.item_id == Itens_Manutencao.id_item
            )
            .join(
                Categoria,
                Itens_Manutencao.categoria_id == Categoria.id_categoria
            )
            .where(
                Ordem_Servico.tipo_manutencao == 'corretiva'
            )
            .group_by(
                Categoria.id_categoria,
                Categoria.nome_categoria
            )
            .order_by(
                func.count(Ordem_Itens.id_lista).desc()
            )
        )

        result_falhas = db.execute(falhas_banco).all()

        total_falhas = sum(
            quantidade for nome, quantidade in result_falhas
        )

        lista_falhas = []

        for nome, quantidade in result_falhas:

            percentual = (quantidade / total_falhas) * 100

            lista_falhas.append({
                "motivo": nome.replace("_", " ").capitalize(),
                "quantidade": quantidade,
                "percentual": round(percentual, 2)
            })

        return jsonify(lista_falhas), 200

    except Exception as e:
        db_session.rollback()
        print(f'Error: {str(e)}')

        return jsonify({
            'msg': "Erro interno do servidor"
        }), 500

@app.route('/get_itens', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaItens,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def get_itens():
    """
    **API para Consulta de Itens de Manutenção**

    ### Endpoint:
    GET /get_itens

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_item": 1,
              "nome_item": "string",
              "descricao": "string",
              "categoria": "string",
              "valor_unitario": 100.0
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_checklists():
    """
    **API para Consulta de Checklists**

    ### Endpoint:
    GET /get_checklist

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_checklist": 1,
              "viatura": {
                  "id_viatura": 1,
                  "placa": "string",
                  "ano": "string",
                  "km_atual": 100.0,
                  "prefixo": "string",
                  "modelo": "string",
                  "status_atual": "disponivel"
              },
              "policial": {
                  "id_policial": 1,
                  "nome": "string",
                  "email": "string",
                  "cargo_patente": "string",
                  "matricula": "string",
                  "papel": "usuario"
              },
              "data_hora": "Wed, 02 Dec 2026 12:00:00 GMT",
              "nivel_oleo": "alto",
              "status_pneu": "ok",
              "giroflex": "ok",
              "sirene": "ok",
              "radio": "ok",
              "kit_emergencia": "ok",
              "km_abertura": 100.0,
              "relatorio_problema": "nenhum",
              "status_check": "abertura"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha no objeto policial. O campo foi omitido do exemplo por segurança; remova-o do retorno real antes de validar a resposta.

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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


@app.route('/get_checklist_id/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaChecklists,
        HTTP_400=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_checklist_id(var_id):
    """
    **API para Consulta de Checklists**

    ### Endpoint:
    GET /get_checklists_id/<var_id>

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - ID do policial.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_checklist": 1,
              "viatura": {
                  "id_viatura": 1,
                  "placa": "string",
                  "ano": "string",
                  "km_atual": 100.0,
                  "prefixo": "string",
                  "modelo": "string",
                  "status_atual": "disponivel"
              },
              "policial": {
                  "id_policial": 1,
                  "nome": "string",
                  "email": "string",
                  "cargo_patente": "string",
                  "matricula": "string",
                  "papel": "usuario"
              },
              "data_hora": "Wed, 02 Dec 2026 12:00:00 GMT",
              "nivel_oleo": "alto",
              "status_pneu": "ok",
              "giroflex": "ok",
              "sirene": "ok",
              "radio": "ok",
              "kit_emergencia": "ok",
              "km_abertura": 100.0,
              "relatorio_problema": "nenhum",
              "status_check": "abertura"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha no objeto policial. O campo foi omitido do exemplo por segurança; remova-o do retorno real antes de validar a resposta.

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
        print('asdas', result_checklist)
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
        HTTP_500=Mensagem
    ),
    tags=["Checklists"]
)
def get_count_check(var_id):
    """
    **API para Contagem de Checklists**

    ### Endpoint:
    GET /get_count_check/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro do policial.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      0
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def get_dados_check(var_id):
    """
    **API para Consulta do Último Checklist**

    ### Endpoint:
    GET /get_dados_check/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro do policial.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "id_checklist": 1,
          "viatura": {
              "id_viatura": 1,
              "placa": "string",
              "ano": "string",
              "km_atual": 100.0,
              "prefixo": "string",
              "modelo": "string",
              "status_atual": "disponivel"
          },
          "policial": {
              "id_policial": 1,
              "nome": "string",
              "email": "string",
              "cargo_patente": "string",
              "matricula": "string",
              "papel": "usuario"
          },
          "data_hora": "string",
          "nivel_oleo": "alto",
          "status_pneu": "ok",
          "giroflex": "ok",
          "sirene": "ok",
          "radio": "ok",
          "kit_emergencia": "ok",
          "km_abertura": 100.0,
          "relatorio_problema": "string",
          "status_check": "abertura"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Checklist não encontrada"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha; remova-o do retorno.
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
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def get_ordem():
    """
    **API para Consulta de Ordens de Serviço**

    ### Endpoint:
    GET /get_ordem

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_ordem": 1,
              "viatura": {
                  "id_viatura": 1,
                  "placa": "string",
                  "ano": "string",
                  "km_atual": 100.0,
                  "prefixo": "string",
                  "modelo": "string",
                  "status_atual": "disponivel"
              },
              "policial": {
                  "id_policial": 1,
                  "nome": "string",
                  "email": "string",
                  "cargo_patente": "string",
                  "matricula": "string",
                  "papel": "usuario"
              },
              "data_abertura": "Wed, 02 Dec 2026 12:00:00 GMT",
              "data_fechamento": null,
              "tipo_manutencao": "preventiva",
              "status_os": "andamento",
              "custo_total": 100.0
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha no objeto policial. O campo foi omitido do exemplo por segurança; remova-o do retorno real antes de validar a resposta.

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
@spec.validate(
    resp=Response(
        HTTP_200=ListaOrdemItens,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def get_ordem_itens():
    """
    **API para Consulta de Ordens de Itens**

    ### Endpoint:
    GET /get_ordem_itens

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_lista": 1,
              "ordem": {
                  "id_ordem": 1,
                  "viatura": {
                      "id_viatura": 1,
                      "placa": "string",
                      "ano": "string",
                      "km_atual": 100.0,
                      "prefixo": "string",
                      "modelo": "string",
                      "status_atual": "disponivel"
                  },
                  "policial": {
                      "id_policial": 1,
                      "nome": "string",
                      "email": "string",
                      "cargo_patente": "string",
                      "matricula": "string",
                      "papel": "usuario"
                  },
                  "data_abertura": "Wed, 02 Dec 2026 12:00:00 GMT",
                  "data_fechamento": null,
                  "tipo_manutencao": "preventiva",
                  "status_os": "andamento",
                  "custo_total": 100.0
              },
              "item": {
                  "id_item": 1,
                  "nome_item": "string",
                  "descricao": "string",
                  "categoria": "string",
                  "valor_unitario": 100.0
              }
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha no objeto policial. O campo foi omitido do exemplo por segurança; remova-o do retorno real antes de validar a resposta.

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
@spec.validate(
    resp=Response(
        HTTP_200=ListaCarros,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Carros"]
)
def get_carros():
    """
    **API para Consulta de Modelos de Carros**

    ### Endpoint:
    GET /get_carros

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_carro": 1,
              "modelo": "string",
              "marca": "string"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
@spec.validate(
    resp=Response(
        HTTP_200=ListaCargos,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Cargos"]
)
def get_cargos():
    """
    **API para Consulta de Cargos**

    ### Endpoint:
    GET /get_cargos

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_cargo": "int",
              "nome_cargo": "string",
              "categoria": "string",
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Valores não encontrados"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
    **API para Consulta de Cargos**

    ### Endpoint:
    GET /get_cargos

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_cargo": "int",
              "nome_cargo": "string",
              "categoria": "string",
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Valores não encontrados"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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
@spec.validate(
    resp=Response(
        HTTP_200=ListaCategorias,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Categorias"]
)
def get_categorias():
    """
    **API para Consulta de Categorias**

    ### Endpoint:
    GET /get_categorias

    ### Parâmetros de Entrada:
    Não possui parâmetros de entrada.

    ### Respostas (JSON):
    * **200 OK:** Lista retornada com sucesso.
      ```json
      [
          {
              "id_categoria": 1,
              "nome_categoria": "string"
          }
      ]
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Valores não encontrados"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: uma consulta sem registros pode retornar uma lista vazia com HTTP 200.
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


@app.route('/info_viatura/<var_id>', methods=['GET'])
@jwt_required()
@spec.validate(
    resp=Response(
        HTTP_200=ListaViaturas,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def info_viatura(var_id):
    """
    **API para Consulta de Viatura por ID**

    ### Endpoint:
    GET /info_viatura/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      [
          {
              "id_viatura": 1,
              "placa": "string",
              "ano": "string",
              "km_atual": 100.0,
              "prefixo": "string",
              "modelo": "string",
              "status_atual": "disponivel"
          }
      ]
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Valores não encontrados"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    A consulta pode retornar uma lista vazia com HTTP 200.

    Observação adicional: Se não houver registros, a consulta pode retornar [] com HTTP 200.
    """
    db = db_session()
    try:
        print(var_id)
        sql_vi = select(Viatura).where(Viatura.id_viatura == int(var_id))
        result_v = db.execute(sql_vi).scalar()

        if not result_v:
            return jsonify({'msg': "Valores não encontrados"}), 400

        return jsonify(result_v.serialize()), 200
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
    **API para Consulta de Policial por ID**

    ### Endpoint:
    GET /log_policial/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro do policial.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "id_policial": 1,
          "nome": "string",
          "email": "string",
          "cargo_patente": "string",
          "matricula": "string",
          "papel": "usuario"
      }
      ```
    * **404 Not Found:** Registro não encontrado.
      ```json
      {
          "msg": "Policial não encontrada"
      }
      ```

    Observação: o serialize atual inclui o hash da senha; remova-o do retorno.
    """
    var_id = int(get_jwt_identity())

    policial = db_session.get(Policial, var_id)

    if not policial:
        return jsonify({"msg": "Policial não encontrada"}), 401

    return jsonify(policial.serialize()), 200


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
    **API para Login**

    ### Endpoint:
    POST /login

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "email": "string (obrigatório) - E-mail",
        "senha": "string (obrigatório) - Senha de acesso"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Policial Encontrado",
          "user": {
              "id_policial": 1,
              "nome": "string",
              "email": "string",
              "cargo_patente": "string",
              "matricula": "string",
              "papel": "usuario"
          }
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
      ```json
      {
          "msg": "Policial não Encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha; remova-o do retorno.

    Observação adicional: A rota não gera token JWT. O código atual imprime a senha no terminal; remova essa impressão.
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
@jwt_required()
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
    **API para Cadastro de Policial**

    ### Endpoint:
    POST /post_policial

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome": "string (obrigatório) - Nome do policial",
        "email": "string (obrigatório) - E-mail",
        "senha": "string (obrigatório) - Senha de acesso",
        "cargo_patente": "inteiro (obrigatório) - ID do cargo"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Registro criado com sucesso.
      ```json
      {
          "msg": "Policial criado com sucesso",
          "id": 1
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Este policial já existe"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: matrícula é gerada automaticamente; papel assume usuario por padrão.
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_201=CadastroResposta,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def post_viatura():
    """
    **API para Cadastro de Viatura**

    ### Endpoint:
    POST /post_viatura

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "placa": "string (obrigatório) - Placa",
        "ano": "string (obrigatório) - Ano de fabricação",
        "km_atual": "float (obrigatório) - Quilometragem atual; zero é rejeitado pela condição atual",
        "modelo": "inteiro (obrigatório) - ID do modelo do carro"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Registro criado com sucesso.
      ```json
      {
          "msg": "Viatura criada com sucesso",
          "id": 1
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Esta viatura já existe"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: prefixo e status_atual são definidos automaticamente.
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
@spec.validate(
    body=Request(ItemEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def post_item():
    """
    **API para Cadastro de Item de Manutenção**

    ### Endpoint:
    POST /post_item

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_item": "string (obrigatório) - Nome do item",
        "descricao": "string (obrigatório) - Descrição do item",
        "categoria_id": "inteiro (obrigatório) - ID da categoria",
        "valor_unitario": "float (obrigatório) - Valor unitário"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Item de manutenção criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    nome_item = dados.get('nome_item')
    descricao = dados.get('descricao')
    categoria_id = dados.get('categoria_id')
    valor_unitario = dados.get('valor_unitario')

    if not nome_item or not descricao or not categoria_id or not valor_unitario:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    try:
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
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def post_checklist():
    """
    **API para Cadastro de Checklist**

    ### Endpoint:
    POST /post_checklist

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "viatura_id": "inteiro (obrigatório) - ID da viatura",
        "policial_id": "inteiro (obrigatório) - ID do policial",
        "nivel_oleo": "string (obrigatório) - alto, medio ou baixo",
        "status_pneu": "string (obrigatório) - ok, intermediario ou ruim",
        "giroflex": "string (obrigatório) - ok ou falta",
        "sirene": "string (obrigatório) - ok ou falta",
        "radio": "string (obrigatório) - ok ou falta",
        "kit_emergencia": "string (obrigatório) - ok ou falta",
        "km_abertura": "float (obrigatório) - Quilometragem",
        "relatorio_problema": "string (opcional) - Relatório de problemas"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Checklist criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação adicional: km_abertura deve ser numérico e não negativo; se ausente, a comparação anterior ao try pode gerar erro não tratado. status_check é calculado automaticamente.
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
    km_abertura = dados.get('km_abertura')

    relatorio_problema = dados.get('relatorio_problema')

    print(f'''todos:
viatura_id:{viatura_id}
policial_id:{policial_id}
nivel_oleo:{nivel_oleo}
status_pneu:{status_pneu}
giroflex:{giroflex}
sirene:{sirene}
radio:{radio}
kit_emergencia:{kit_emergencia}
km_abertura:{km_abertura}
relatorio_problema:{relatorio_problema}
''')

    if not relatorio_problema:
        relatorio_problema = "nenhum"

    if not nivel_oleo or not viatura_id or not policial_id or not status_pneu or km_abertura < 0 or not giroflex or not sirene or not radio or not kit_emergencia:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    status_checklist = (select(Checklist_Turno.status_check).where(
        Checklist_Turno.viatura_id == int(viatura_id))
                        .order_by(Checklist_Turno.id_checklist.desc()))
    result_check = db_session.execute(status_checklist).scalars().first()

    if not result_check:
        status_check = "abertura"
    else:
        if result_check == "abertura":
            status_check = "fechamento"
        else:
            status_check = "abertura"

    viatura = select(Viatura).where(Viatura.id_viatura == int(viatura_id)).with_for_update()
    result_v = db_session.execute(viatura).scalar_one_or_none()
    print('viatura',result_v.status_atual)

    if not result_v:
        db_session.rollback()
        return jsonify({"msg": "Viatura não encontrada"}), 400

    pontos = 0

    pontos += {"alto": 0, "medio": 1, "baixo": 2}[nivel_oleo]
    pontos += {"ok": 0, "intermediario": 3, "ruim": 6}[status_pneu]

    if giroflex == "falta":
        pontos += 4

    if sirene == "falta":
        pontos += 3

    if radio == "falta":
        pontos += 4

    if kit_emergencia == "falta":
        pontos += 1

    if pontos > 0:
        status_viatura = "alerta"
    else:
        status_viatura = "disponivel"

    if result_v.status_atual != "oficina":
        result_v.status_atual = status_viatura

    result_v.status_atual = status_viatura

    try:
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
        db_session.commit()

        info = {
            "msg": "Checklist criado com sucesso",
            "ID": new_p.id_checklist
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
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def post_ordem_servico():
    """
    **API para Cadastro de Ordem de Serviço**

    ### Endpoint:
    POST /post_ordem_servico

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "viatura_id": "inteiro (obrigatório) - ID da viatura",
        "policial_id": "inteiro (obrigatório) - ID do policial",
        "tipo_manutencao": "string (obrigatório) - preventiva ou corretiva",
        "status_os": "string (obrigatório) - andamento ou concluida",
        "custo_total": "float (obrigatório) - Custo total"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de serviço criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: custo_total é recebido, mas não é atribuído ao objeto.

    Observação adicional: O campo custo_total é recebido, mas não é passado ao construtor; o cadastro pode falhar com HTTP 500.
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    viatura_id = dados.get('viatura_id')
    policial_id = dados.get('policial_id')
    tipo_manutencao = dados.get('tipo_manutencao')
    status_os = dados.get('status_os')
    custo_total = dados.get('custo_total', 0)

    if not viatura_id or not policial_id or not tipo_manutencao or not status_os or not custo_total:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    try:
        viatura = select(Viatura).where(
            Viatura.id_viatura == int(viatura_id)
        ).with_for_update()
        result_v = db_session.execute(viatura).scalar_one_or_none()

        if not result_v:
            db_session.rollback()
            return jsonify({"msg": "Viatura não encontrada"}), 400

        if result_v.status_atual == "alerta" and status_os == "andamento":
            result_v.status_atual = "oficina"


        new_p = Ordem_Servico(viatura_id=viatura_id, policial_id=policial_id, tipo_manutencao=tipo_manutencao,
                              status_os=status_os, custo_total=custo_total)
        db_session.add(new_p)
        db_session.commit()

        info = {
            "msg": "Ordem de serviço criado com sucesso",
            "ID": new_p.id_ordem
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_ordem_itens', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(OrdemItensEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def post_ordem_itens():
    """
    **API para Cadastro de Ordem de Itens**

    ### Endpoint:
    POST /post_ordem_itens

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "os_id": "inteiro (obrigatório) - ID da ordem de serviço",
        "item_id": "inteiro (obrigatório) - ID do item"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de itens criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Dados não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
    """
    dados = request.get_json()
    if not dados:
        return jsonify({'msg': "Dados não encontrados"}), 400
    os_id = dados.get('os_id')
    item_id = dados.get('item_id')

    if not os_id or not item_id:
        return jsonify({'msg': "Credenciais invalidas"}), 400

    sql_oi = select(Ordem_Itens).where(Ordem_Itens.os_id == os_id)
    result_oi = db_session.execute(sql_oi).scalar()

    if result_oi:
        return jsonify({"msg": "Lista já atribuida"}), 500

    try:

        new_p = Ordem_Itens(os_id=os_id, item_id=item_id)
        db_session.add(new_p)
        db_session.commit()

        info = {
            "msg": "Ordem de itens criado com sucesso",
            "ID": new_p.id_lista
        }

        return jsonify(info), 201
    except Exception as e:
        db_session.rollback()
        print(f'Error: {e}')
        return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/post_cargo', methods=['POST'])
@jwt_required()
@spec.validate(
    body=Request(CargoEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Cargos"]
)
def post_cargo():
    """
    **API para Cadastro de Cargo**

    ### Endpoint:
    POST /post_cargo

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_cargo": "string (obrigatório) - Nome do cargo",
        "categoria": "string (obrigatório) - Categoria do cargo"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de itens criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o model exige permicao, mas a rota não recebe esse campo.

    Observação adicional: O model exige permicao, mas a rota não recebe nem grava esse campo; o cadastro pode falhar com HTTP 500.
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
@spec.validate(
    body=Request(CarroEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Carros"]
)
def post_modelo():
    """
    **API para Cadastro de Modelo de Carro**

    ### Endpoint:
    POST /post_modelo

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "modelo": "string (obrigatório) - Nome do modelo",
        "marca": "string (obrigatório) - Marca do carro"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de itens criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(CategoriaEntrada),
    resp=Response(
        HTTP_201=CadastroRespostaID,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Categorias"]
)
def post_categoria():
    """
    **API para Cadastro de Categoria**

    ### Endpoint:
    POST /post_categoria

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_categ": "string (obrigatório) - Nome da categoria"
    }
    ```

    ### Respostas (JSON):
    * **201 Created:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de itens criado com sucesso",
          "ID": 1
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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


@app.route('/put_policial/<var_id>', methods=['PUT'])
@jwt_required()
@spec.validate(
    body=Request(PolicialAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem
    ),
    tags=["Policiais"]
)
def put_policial(var_id):
    """
    **API para Atualização de Dados do Policial**

    ### Endpoint:
    PUT /put_policial/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - ID do policial.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome": "string (obrigatório) - Nome atualizado",
        "email": "string (obrigatório) - E-mail atualizado",
        "cargo_patente": "inteiro (obrigatório) - ID do cargo"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Policial atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Policial não encontrado"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def put_viatura(var_id):
    """
    **API para Atualização de Viatura**

    ### Endpoint:
    PUT /put_viatura/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "placa": "string (obrigatório) - Placa",
        "ano": "string (obrigatório) - Ano de fabricação",
        "km_atual": "float (obrigatório) - Quilometragem atual",
        "modelo": "inteiro (obrigatório) - ID do modelo"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Viatura atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Viatura não encontrado"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ItemAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def put_item(var_id):
    """
    **API para Atualização de Item de Manutenção**

    ### Endpoint:
    PUT /put_item/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_item": "string (obrigatório) - Nome do item",
        "descricao": "string (obrigatório) - Descrição do item",
        "categoria_falha": "inteiro (obrigatório) - ID pretendido da categoria",
        "valor_unitario": "float (obrigatório) - Valor unitário"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Item de manutenção atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Itens de manutenção não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: categoria_falha não corresponde ao atributo categoria_id do model.

    Observação adicional: A rota recebe categoria_falha, mas esse atributo não é mapeado no model; a categoria_id não é atualizada.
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
@spec.validate(
    body=Request(ChecklistAtualizar),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_403=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def put_checklist_turno(var_id):
    """
    **API para Atualização de Checklist**

    ### Endpoint:
    PUT /put_checklist_turno/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "viatura_id": "inteiro (obrigatório) - ID da viatura",
        "policial_id": "inteiro (obrigatório) - ID do policial",
        "nivel_oleo": "string (obrigatório) - alto, medio ou baixo",
        "status_pneu": "string (obrigatório) - ok, intermediario ou ruim",
        "km_abertura": "float (obrigatório) - Quilometragem",
        "relatorio_problema": "string (obrigatório) - Relatório de problemas"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Checklist atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Checklist não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
    """
    editar = select(Checklist_Turno).where(Checklist_Turno.id_checklist == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Checklist não encontrados"}), 400

    policial_id = int(get_jwt_identity())

    if result.policial_id != policial_id:
        return jsonify({"msg": "Acesso negado"}), 403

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
@spec.validate(
    body=Request(OrdemServicoEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def put_ordem_servico(var_id):
    """
    **API para Atualização de Ordem de Serviço**

    ### Endpoint:
    PUT /put_ordem_servico/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "viatura_id": "inteiro (obrigatório) - ID da viatura",
        "policial_id": "inteiro (obrigatório) - ID do policial",
        "tipo_manutencao": "string (obrigatório) - preventiva ou corretiva",
        "status_os": "string (obrigatório) - andamento ou concluida",
        "custo_total": "float (obrigatório) - Custo total"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de serivço atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Ordem de serviço não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
    """
    editar = select(Ordem_Servico).where(Ordem_Servico.id_ordem == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Ordem de serviço não encontrados"}), 400

    if request.method == 'PUT':
        dados = request.get_json()
        viatura_id = dados.get('viatura_id')
        policial_id = dados.get('policial_id')
        tipo_manutencao = dados.get('tipo_manutencao')
        status_os = dados.get('status_os')
        custo_total = dados.get('custo_total')
        if not viatura_id or not policial_id or not tipo_manutencao or not status_os or not custo_total:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.viatura_id = viatura_id
            result.policial_id = policial_id
            result.tipo_manutencao = tipo_manutencao
            result.status_os = status_os
            result.custo_total = custo_total
            db_session.commit()
            return jsonify({"msg": "Ordem de serivço atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/put_ordem_itens/<var_id>', methods=['PUT'])
@jwt_required()
@spec.validate(
    body=Request(OrdemItensEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def put_ordem_itens(var_id):
    """
    **API para Atualização de Ordem de Itens**

    ### Endpoint:
    PUT /put_ordem_itens/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "os_id": "inteiro (obrigatório) - ID da ordem de serviço",
        "item_id": "inteiro (obrigatório) - ID do item"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de itens atualizado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Ordem de itens não encontrados"
      }
      ```
      ```json
      {
          "msg": "Credenciais invalidas"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
    """
    editar = select(Ordem_Itens).where(Ordem_Itens.id_lista == int(var_id))
    result = db_session.execute(editar).scalar_one_or_none()

    if not result:
        return jsonify({"msg": "Ordem de itens não encontrados"}), 400

    if request.method == 'PUT':
        dados = request.get_json()
        os_id = dados.get('os_id')
        item_id = dados.get('item_id')

        if not os_id or not item_id:
            return jsonify({'msg': "Credenciais invalidas"}), 400

        try:
            result.os_id = os_id
            result.item_id = item_id
            db_session.commit()
            return jsonify({"msg": "Ordem de itens atualizado com sucesso!"}), 200

        except Exception as e:
            db_session.rollback()
            print(f'Error: {e}')
            return jsonify({'msg': "Erro interno do servidor"}), 500


@app.route('/delete_policial/<var_id>', methods=['DELETE'])
@jwt_required()
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def delete_policial(var_id):
    """
    **API para Remoção de Policial**

    ### Endpoint:
    DELETE /delete_policial/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - ID do policial.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Policial deletado com sucesso!"
      }
      ```
    * **400 Bad Request:** Condição de erro prevista no código.
      ```json
      {
          "msg": "Policial não encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional capturada.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem
    ),
    tags=["Viaturas"]
)
def delete_viatura(var_id):
    """
    **API para Remoção de Viatura**

    ### Endpoint:
    DELETE /delete_viatura/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Viatura deletada com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Viatura não encontrada"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def delete_item(var_id):
    """
    **API para Remoção de Item de Manutenção**

    ### Endpoint:
    DELETE /delete_item/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Itens_Manutencao deletado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Itens_Manutencao não encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def delete_checklist(var_id):
    """
    **API para Remoção de Checklist**

    ### Endpoint:
    DELETE /delete_checklist/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Checklist deletado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Checklist não encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Serviço"]
)
def delete_ordem_servico(var_id):
    """
    **API para Remoção de Ordem de Serviço**

    ### Endpoint:
    DELETE /delete_ordem_servico/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordem de serviço deletada com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Ordem de serviço não encontrada"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(ViaturaEntrada),
    resp=Response(
        HTTP_200=Mensagem,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Ordens de Itens"]
)
def delete_ordem_itens(var_id):
    """
    **API para Remoção de Ordem de Itens**

    ### Endpoint:
    DELETE /delete_ordem_itens/{var_id}

    ### Parâmetros de Path:
    * `var_id`: inteiro (obrigatório) - Identificador do registro.

    ### Parâmetros de Entrada:
    Não possui corpo JSON.

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      {
          "msg": "Ordens de itens deletado com sucesso!"
      }
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Ordens de itens não encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```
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
@spec.validate(
    body=Request(PesquisaPolicial),
    resp=Response(
        HTTP_200=ListaPoliciais,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Policiais"]
)
def pesquisar_policial():
    """
    **API para Pesquisa de Policiais**

    ### Endpoint:
    POST /pesquisar_policial

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome": "string (obrigatório) - Nome para pesquisa"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      [
          {
              "id_policial": 1,
              "nome": "string",
              "email": "string",
              "cargo_patente": "string",
              "matricula": "string",
              "papel": "usuario"
          }
      ]
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Nenhum policial encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    Observação: o serialize atual inclui o hash da senha; remova-o do retorno.

    A consulta pode retornar uma lista vazia com HTTP 200.

    Observação adicional: Se não houver correspondências, retorna [] com HTTP 200.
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
        HTTP_500=Mensagem,
    ),
    tags=["Viaturas"]
)
def pesquisar_viatura():
    """
    **API para Pesquisa de Viaturas**

    ### Endpoint:
    POST /pesquisar_viatura

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "prefixo": "string (obrigatório) - Prefixo para pesquisa"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      [
          {
              "id_viatura": 1,
              "placa": "string",
              "ano": "string",
              "km_atual": 100.0,
              "prefixo": "string",
              "modelo": "string",
              "status_atual": "disponivel"
          }
      ]
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Prefixo não encontrado"
      }
      ```
      ```json
      {
          "msg": "Nenhuma viatura encontrada"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    A consulta pode retornar uma lista vazia com HTTP 200.

    Observação adicional: Se não houver registros, a consulta pode retornar [] com HTTP 200.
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
@spec.validate(
    body=Request(PesquisaItem),
    resp=Response(
        HTTP_200=ListaItens,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Itens de Manutenção"]
)
def pesquisar_itens():
    """
    **API para Pesquisa de Itens de Manutenção**

    ### Endpoint:
    POST /pesquisar_itens

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_item": "string (obrigatório) - Nome do item"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      [
          {
              "id_item": 1,
              "nome_item": "string",
              "descricao": "string",
              "categoria": "string",
              "valor_unitario": 10.0
          }
      ]
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Nenhum item encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    A consulta pode retornar uma lista vazia com HTTP 200.

    Observação adicional: Se não houver correspondências, retorna [] com HTTP 200.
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
@spec.validate(
    body=Request(PesquisaViatura),
    resp=Response(
        HTTP_200=ListaChecklists,
        HTTP_400=Mensagem,
        HTTP_500=Mensagem,
    ),
    tags=["Checklists"]
)
def pesquisar_check():
    """
    **API para Pesquisa de Itens de Manutenção**

    ### Endpoint:
    POST /pesquisar_itens

    ### Parâmetros de Entrada (JSON):
    ```json
    {
        "nome_item": "string (obrigatório) - Nome do item"
    }
    ```

    ### Respostas (JSON):
    * **200 OK:** Operação realizada com sucesso.
      ```json
      [
          {
              "id_item": 1,
              "nome_item": "string",
              "descricao": "string",
              "categoria": "string",
              "valor_unitario": 10.0
          }
      ]
      ```
    * **400 Bad Request:** Requisição inválida ou registro não encontrado.
      ```json
      {
          "msg": "Nenhum item encontrado"
      }
      ```
    * **500 Internal Server Error:** Falha operacional.
      ```json
      {
          "msg": "[Descricao do Erro]"
      }
      ```

    A consulta pode retornar uma lista vazia com HTTP 200.

    Observação adicional: Se não houver correspondências, retorna [] com HTTP 200.
    """
    dados = request.get_json()
    check_l = dados.get('prefixo')

    if not check_l:
        return jsonify({"msg": "Nenhuma checklist encontrada"}), 400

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
    app.run(debug=True, port=enumerar_rota(1), host='0.0.0.0')
