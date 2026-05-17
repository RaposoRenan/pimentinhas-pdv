from database import SessionLocal, engine
from models import Base, Categoria, ItemCardapio, Mesa, Usuario

CARDAPIO = [
    ("Lanches de Hambúrguer", 1, [
        ("Americano", 23.00),
        ("Misto Quente", 19.00),
        ("Vegetariano", 25.00),
        ("X-Burguer", 21.00),
        ("X-Salada", 22.00),
        ("X-Bacon", 28.00),
        ("X-Egg", 22.00),
        ("X-Salada Bacon", 28.00),
        ("X-Salada Egg", 23.00),
        ("X-Egg Bacon", 29.00),
        ("X-Tudo", 33.00),
        ("Hambúrguer da Casa", 48.00),
    ]),
    ("Lanches de Filé de Frango", 2, [
        ("Peito Simples", 25.00),
        ("Peito Salada", 27.00),
        ("Peito Bacon", 34.00),
        ("Peito Egg", 27.00),
        ("Peito Salada Bacon", 35.00),
        ("Peito Salada Egg", 28.00),
        ("Peito Egg Bacon", 35.00),
        ("Peito Tudo", 39.00),
        ("Peito da Casa", 54.00),
    ]),
    ("Lanches de Filé Mignon", 3, [
        ("Bauru", 43.00),
        ("Filé Simples", 38.00),
        ("Filé Salada", 39.00),
        ("Filé Bacon", 43.00),
        ("Filé Egg", 39.00),
        ("Filé Salada Bacon", 44.00),
        ("Filé Salada Egg", 41.00),
        ("Filé Egg Bacon", 45.00),
        ("Filé Tudo", 49.00),
        ("Filé da Casa", 71.00),
    ]),
    ("Lanches de Lombo", 4, [
        ("Lombo Simples", 25.00),
        ("Lombo Salada", 27.00),
        ("Lombo Bacon", 34.00),
        ("Lombo Egg", 27.00),
        ("Lombo Salada Bacon", 34.00),
        ("Lombo Egg Bacon", 35.00),
        ("Lombo Tudo", 39.00),
        ("Lombo da Casa", 51.00),
    ]),
    ("Lanches de Calabresa", 5, [
        ("Calabresa Simples", 25.00),
        ("Calabresa Salada", 27.00),
        ("Calabresa Bacon", 32.00),
        ("Calabresa Egg", 27.00),
        ("Calabresa Salada Bacon", 33.00),
        ("Calabresa Salada Egg", 28.00),
        ("Calabresa Egg Bacon", 33.00),
        ("Calabresa Tudo", 38.00),
        ("Calabresa da Casa", 54.00),
    ]),
    ("Cachorro Quente", 6, [
        ("Cachorro Quente Tradicional", 16.00),
        ("Cachorro Quente Carne", 20.00),
        ("Cachorro Quente Frango", 20.00),
        ("Cachorro Quente Misto", 20.00),
        ("Cachorro Quente Pizza", 20.00),
        ("Cachorro Quente Especial", 30.00),
    ]),
    ("Especiais no Prato", 7, [
        ("Especial de Mignon", 63.00),
        ("Especial de Frango", 52.00),
        ("Especial de Lombo", 53.00),
        ("Especial de Calabresa", 52.00),
    ]),
    ("Beirutes", 8, [
        ("Beirute Filé de Frango", 52.00),
        ("Beirute Filé Mignon", 66.00),
        ("Beirute Presunto", 42.00),
        ("Beirute Lombo", 53.00),
        ("Beirute Calabresa", 52.00),
        ("Beirute Vegetariano", 44.00),
    ]),
    ("Omeletes", 9, [
        ("Omelete Simples", 29.00),
        ("Omelete Frango", 43.00),
        ("Omelete Filé Mignon", 53.00),
        ("Omelete Lombo", 44.00),
        ("Omelete Calabresa", 41.00),
    ]),
    ("Porções", 10, [
        ("Porção Calabresa", 55.00),
        ("Porção Salame", 45.00),
        ("Porção Filé de Frango", 65.00),
        ("Porção Filé Mignon", 92.00),
        ("Porção Lombo", 68.00),
    ]),
    ("Bebidas", 11, [
        ("Água Mineral 500ml", 4.00),
        ("Refrigerante Lata 350ml", 7.00),
        ("Refrigerante 600ml", 10.00),
        ("Refrigerante 1L", 12.00),
        ("Suco Natural 300ml", 8.00),
        ("Energético 473ml", 15.00),
        ("Cerveja Lata 350ml", 7.00),
        ("Cerveja Long Neck 355ml", 9.00),
        ("Cerveja 600ml Gelada", 16.00),
    ]),
]


def seed():
    from config import NUM_MESAS
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Categoria).count() == 0:
            for nome_cat, ordem, itens in CARDAPIO:
                cat = Categoria(nome=nome_cat, ordem=ordem)
                db.add(cat)
                db.flush()
                for nome_item, preco in itens:
                    db.add(ItemCardapio(categoria_id=cat.id, nome=nome_item, preco=preco))
            db.commit()
            print("Cardápio populado com sucesso!")

        if db.query(Mesa).count() == 0:
            for i in range(1, NUM_MESAS + 1):
                db.add(Mesa(numero=i))
            db.commit()
            print(f"{NUM_MESAS} mesas criadas com sucesso!")

        if db.query(Usuario).count() == 0:
            from services.auth import hash_senha
            db.add(Usuario(
                nome="Administrador",
                username="admin",
                senha_hash=hash_senha("admin123"),
                perfil="admin",
                ativo=True,
            ))
            db.commit()
            print("Usuário admin criado — login: admin / senha: admin123")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
