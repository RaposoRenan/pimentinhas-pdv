from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from database import Base


class Categoria(Base):
    __tablename__ = "categorias"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    ordem = Column(Integer, default=0)
    itens = relationship("ItemCardapio", back_populates="categoria", order_by="ItemCardapio.nome")


class ItemCardapio(Base):
    __tablename__ = "cardapio"
    id = Column(Integer, primary_key=True, index=True)
    categoria_id = Column(Integer, ForeignKey("categorias.id"))
    nome = Column(String, nullable=False)
    preco = Column(Float, nullable=False)
    disponivel = Column(Boolean, default=True)
    categoria = relationship("Categoria", back_populates="itens")
    itens_pedido = relationship("ItemPedido", back_populates="item")


class Mesa(Base):
    __tablename__ = "mesas"
    id = Column(Integer, primary_key=True, index=True)
    numero = Column(Integer, unique=True, nullable=False)
    # livre | ocupada
    status = Column(String, default="livre")
    pedidos = relationship("Pedido", back_populates="mesa")
    pagamentos = relationship("Pagamento", back_populates="mesa")


class Pedido(Base):
    __tablename__ = "pedidos"
    id = Column(Integer, primary_key=True, index=True)
    mesa_id = Column(Integer, ForeignKey("mesas.id"))
    criado_em = Column(DateTime, default=datetime.now)
    # aberto | em_preparo | pronto | pago | cancelado
    status = Column(String, default="aberto")
    mesa = relationship("Mesa", back_populates="pedidos")
    itens = relationship("ItemPedido", back_populates="pedido", cascade="all, delete-orphan")


class ItemPedido(Base):
    __tablename__ = "itens_pedido"
    id = Column(Integer, primary_key=True, index=True)
    pedido_id = Column(Integer, ForeignKey("pedidos.id"))
    item_id = Column(Integer, ForeignKey("cardapio.id"))
    quantidade = Column(Integer, nullable=False)
    observacao = Column(Text, default="")
    preco_unitario = Column(Float, nullable=False)
    pedido = relationship("Pedido", back_populates="itens")
    item = relationship("ItemCardapio", back_populates="itens_pedido")


class Pagamento(Base):
    __tablename__ = "pagamentos"
    id = Column(Integer, primary_key=True, index=True)
    mesa_id = Column(Integer, ForeignKey("mesas.id"))
    valor_total = Column(Float, nullable=False)
    # dinheiro | cartao_credito | cartao_debito | pix
    forma = Column(String, nullable=False)
    troco = Column(Float, default=0.0)
    pago_em = Column(DateTime, default=datetime.now)
    mesa = relationship("Mesa", back_populates="pagamentos")


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    username = Column(String, unique=True, nullable=False, index=True)
    senha_hash = Column(String, nullable=False)
    # admin | caixa | atendente | cozinha
    perfil = Column(String, nullable=False)
    ativo = Column(Boolean, default=True)
    criado_em = Column(DateTime, default=datetime.now)
