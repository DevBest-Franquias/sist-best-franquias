"""Migrações numeradas da nova versão.

Regras (para não perder dado do sistema atual):
- uma migração nunca muda de número nem de conteúdo depois de publicada: corrigir = migração nova;
- só mexe em tabelas "v2_"; tabela do sistema atual só ganha coluna nova (e pela lista NEW_COLUMNS);
- nada de apagar ou renomear coluna com dado. Primeiro copia, confere, e só numa versão seguinte remove.

As tabelas novas nascem pelo create_all (models.py); aqui ficam os passos que o create_all não faz
(dados iniciais, índices, ajustes) e o registro de que cada passo já rodou, com data.
"""

from sqlalchemy import text


def _initial(conn) -> None:
    """2.0.0-alfa.1: tabelas v2_document e v2_schema_migration (criadas pelo create_all)."""


def _user_access(conn) -> None:
    """2.0.0-alfa.3: tabela v2_user_access (perfis de acesso da V0), criada pelo create_all."""


MIGRATIONS = [
    (1, "2.0.0-alfa.1 · documentos compartilhados das páginas da nova versão", _initial),
    (2, "2.0.0-alfa.3 · perfis de acesso de cada pessoa na nova versão (V0)", _user_access),
]


def migration_ids() -> list[int]:
    return [number for number, _name, _fn in MIGRATIONS]


def run_migrations(conn) -> list[int]:
    """Aplica, em ordem, as migrações que ainda não rodaram neste banco. Devolve as aplicadas agora."""
    applied = {row[0] for row in conn.execute(text("SELECT version FROM v2_schema_migration"))}
    done = []
    for number, name, step in sorted(MIGRATIONS, key=lambda m: m[0]):
        if number in applied:
            continue
        step(conn)
        conn.execute(text("INSERT INTO v2_schema_migration (version, name, applied_at) "
                          "VALUES (:v, :n, CURRENT_TIMESTAMP)"), {"v": number, "n": name})
        done.append(number)
    return done
