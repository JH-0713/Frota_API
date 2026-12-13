from pydantic import BaseModel, Field, RootModel
from typing import Literal, Optional


# Respostas gerais

class Mensagem(BaseModel):
    msg: str


class CadastroResposta(BaseModel):
    msg: str
    id: int


class CadastroRespostaID(BaseModel):
    msg: str
    ID: int


class ParametroID(BaseModel):
    var_id: int


# Cargos

class CargoEntrada(BaseModel):
    nome_cargo: str = Field(max_length=255)
    categoria: str = Field(max_length=255)


class CargoResposta(BaseModel):
    id_cargo: int
    nome_cargo: str
    categoria: str


class ListaCargos(RootModel[list[CargoResposta]]):
    pass


# Policiais

class PolicialEntrada(BaseModel):
    nome: str = Field(max_length=255)
    email: str = Field(max_length=255)
    senha: str
    cargo_patente: int


class PolicialAtualizar(BaseModel):
    nome: str = Field(max_length=255)
    email: str = Field(max_length=255)
    cargo_patente: int


class PolicialResposta(BaseModel):
    id_policial: int
    nome: str
    email: str
    cargo_patente: str
    matricula: str
    papel: Literal["admin", "usuario"]


class ListaPoliciais(RootModel[list[PolicialResposta]]):
    pass


class PesquisaPolicial(BaseModel):
    nome: str


# Login

class LoginEntrada(BaseModel):
    email: str
    senha: str


class LoginResposta(BaseModel):
    msg: str
    user: PolicialResposta
    access_token: str


# Modelos de carros

class CarroEntrada(BaseModel):
    modelo: str = Field(max_length=255)
    marca: str = Field(max_length=255)


class CarroResposta(BaseModel):
    id_carro: int
    modelo: str
    marca: str


class ListaCarros(RootModel[list[CarroResposta]]):
    pass


# Viaturas

class ViaturaEntrada(BaseModel):
    placa: str = Field(max_length=255)
    ano: str = Field(max_length=255)
    km_atual: float
    modelo: int


class ViaturaResposta(BaseModel):
    id_viatura: int
    placa: str
    ano: str
    km_atual: float
    prefixo: str
    modelo: str
    status_atual: Literal[
        "disponivel",
        "oficina",
        "alerta"
    ]


class ListaViaturas(RootModel[list[ViaturaResposta]]):
    pass


class ContagemViatura(RootModel[int]):
    pass


class PesquisaViatura(BaseModel):
    prefixo: str


# Categorias

class CategoriaEntrada(BaseModel):
    nome_categ: str = Field(max_length=255)


class CategoriaResposta(BaseModel):
    id_categoria: int
    nome_categoria: str


class ListaCategorias(RootModel[list[CategoriaResposta]]):
    pass


# Itens de manutenção

class ItemEntrada(BaseModel):
    nome_item: str = Field(max_length=255)
    descricao: str
    categoria_id: int
    valor_unitario: float


class ItemAtualizar(BaseModel):
    nome_item: str = Field(max_length=255)
    descricao: str
    categoria_falha: int
    valor_unitario: float


class ItemResposta(BaseModel):
    id_item: int
    nome_item: str
    descricao: str
    categoria: str
    valor_unitario: float


class ListaItens(RootModel[list[ItemResposta]]):
    pass


class PesquisaItem(BaseModel):
    nome_item: str


# Checklists


class ChecklistEntrada(BaseModel):
    viatura_id: int
    policial_id: int

    nivel_oleo: Literal["alto", "medio", "baixo"]

    status_pneu: Literal["ok", "intermediario", "ruim"]

    giroflex: Literal["ok", "falta"]
    sirene: Literal["ok", "falta"]
    radio: Literal["ok", "falta"]
    kit_emergencia: Literal["ok", "falta"]

    km_abertura: float = Field(ge=0)

    relatorio_problema: Optional[str] = "nenhum"


class ChecklistAtualizar(BaseModel):
    viatura_id: int
    policial_id: int

    nivel_oleo: Literal["alto", "medio", "baixo"]

    status_pneu: Literal["ok", "intermediario", "ruim"]

    giroflex: Literal['ok', 'falta']
    sirene: Literal['ok', 'falta']
    radio: Literal['ok', 'falta']
    kit_emergencia: Literal['ok', 'falta']

    km_abertura: float
    relatorio_problema: str


class ChecklistResposta(BaseModel):
    id_checklist: int

    viatura: ViaturaResposta
    policial: PolicialResposta

    data_hora: str

    nivel_oleo: Literal["alto", "medio", "baixo"]

    status_pneu: Literal["ok", "intermediario", "ruim"]

    giroflex: Literal["ok", "falta"]
    sirene: Literal["ok", "falta"]
    radio: Literal["ok", "falta"]
    kit_emergencia: Literal["ok", "falta"]

    km_abertura: float
    relatorio_problema: str

    status_check: Literal["abertura", "fechamento", "impedida"]


class ChecklistCadastroResposta(CadastroRespostaID):
    status_check: Literal["abertura", "fechamento", "impedida"]


class ListaChecklists(RootModel[list[ChecklistResposta]]):
    pass


class ContagemChecklist(RootModel[int]):
    pass


# Falhas

class FalhaViaturaEntrada(BaseModel):
    checklist_id: int


class FalhaViaturaResposta(BaseModel):
    id_falha: int

    viatura: ViaturaResposta
    checklist: ChecklistResposta

    problema: str

    status_falha: Literal[
        "pendente",
        "manutencao",
        "resolvida"
    ]


class ListaFalhasViatura(RootModel[list[FalhaViaturaResposta]]):
    pass


class FalhaResposta(BaseModel):
    motivo: str
    quantidade: int
    percentual: float


class ListaFalhas(RootModel[list[FalhaResposta]]):
    pass


# Ordens de serviço

class OrdemServicoEntrada(BaseModel):
    viatura_id: int
    checklist_id: int


class OrdemServicoAtualizar(BaseModel):
    status_os: Literal[
        "aceita",
        "andamento",
        "concluida",
        "cancelada"
    ]

    itens: list[int] = Field(default_factory=list)
    motivo_cancelamento: Optional[str] = None


class OrdemServicoResposta(BaseModel):
    id_ordem: int

    policial: PolicialResposta
    falha: FalhaViaturaResposta

    motivo_cancelamento: Optional[str] = None

    data_abertura: str
    data_fechamento: Optional[str]

    status_os: Literal[
        "solicitada",
        "aceita",
        "andamento",
        "concluida",
        "cancelada"
    ]

    custo_total: float


class ListaOrdens(RootModel[list[OrdemServicoResposta]]):
    pass


# Ordens de itens

class OrdemItensEntrada(BaseModel):
    os_id: int
    item_id: int


class OrdemItensResposta(BaseModel):
    id_os_item: int

    ordem: OrdemServicoResposta
    item: ItemResposta


class ListaOrdemItens(RootModel[list[OrdemItensResposta]]):
    pass
