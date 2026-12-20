import sqlite3
import os
import uuid
from datetime import datetime

class DatabaseManager:
    def __init__(self, db_name="lu_art_fest.db"):
        # Define o caminho do banco de dados
        self.db_path = db_name
        self.conn = self._get_connection()
        self._create_tables()

    def _get_connection(self):
        # Adicionado check_same_thread=False para permitir a sincronização em segundo plano
        return sqlite3.connect(self.db_path, isolation_level=None, check_same_thread=False)

    def _create_tables(self):
        # Ativa chaves estrangeiras no SQLite
        self.conn.execute("PRAGMA foreign_keys = ON;")
        
        queries = [
            # 1. Clientes
            """
            CREATE TABLE IF NOT EXISTS clientes (
                id TEXT PRIMARY KEY,
                nome_completo TEXT NOT NULL,
                cpf TEXT,
                telefone TEXT,
                email TEXT,
                endereco_rua TEXT,
                endereco_numero TEXT,
                endereco_bairro TEXT,
                endereco_cidade TEXT,
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 2. Tipos de Evento (Dinâmico)
            """
            CREATE TABLE IF NOT EXISTS tipos_evento (
                id TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 3. Inventário (Móveis e Kits)
            """
            CREATE TABLE IF NOT EXISTS inventario (
                id TEXT PRIMARY KEY,
                nome_item TEXT NOT NULL,
                categoria TEXT,
                quantidade_total INTEGER DEFAULT 1,
                status_conservacao TEXT DEFAULT 'Normal',
                is_kit INTEGER DEFAULT 0, 
                valor_aluguel REAL DEFAULT 0.0,
                foto_url TEXT,
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 4. Composição do Kit (Quais itens formam o kit)
            """
            CREATE TABLE IF NOT EXISTS kit_composicao (
                id TEXT PRIMARY KEY,
                kit_id TEXT REFERENCES inventario(id) ON DELETE CASCADE,
                item_id TEXT REFERENCES inventario(id) ON DELETE CASCADE,
                quantidade INTEGER DEFAULT 1
            );
            """,
            
            # 5. Eventos
            """
            CREATE TABLE IF NOT EXISTS eventos (
                id TEXT PRIMARY KEY,
                cliente_id TEXT REFERENCES clientes(id),
                tipo_evento_id TEXT REFERENCES tipos_evento(id),
                data_evento TEXT,
                data_desmontagem TEXT,
                status TEXT DEFAULT 'Orçamento',
                endereco_rua TEXT,
                endereco_numero TEXT,
                endereco_bairro TEXT,
                endereco_cidade TEXT,
                valor_total REAL,
                forma_pagamento TEXT,
                horas_antecedencia INTEGER DEFAULT 2,
                qtd_ajudantes INTEGER DEFAULT 0,
                qtd_recepcionistas INTEGER DEFAULT 0,
                horario_chegada_equipe TEXT DEFAULT '',
                observacoes_montagem TEXT DEFAULT '',
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 6. Itens Alugados por Evento
            """
            CREATE TABLE IF NOT EXISTS itens_do_evento (
                id TEXT PRIMARY KEY,
                evento_id TEXT REFERENCES eventos(id) ON DELETE CASCADE,
                item_id TEXT REFERENCES inventario(id),
                quantidade_alugada INTEGER DEFAULT 1,
                status_entrega TEXT DEFAULT 'Pendente',
                observacao_devolucao TEXT DEFAULT '',
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 7. Financeiro
            """
            CREATE TABLE IF NOT EXISTS financeiro (
                id TEXT PRIMARY KEY,
                evento_id TEXT UNIQUE REFERENCES eventos(id) ON DELETE CASCADE,
                valor_recebido REAL DEFAULT 0.0,
                despesas REAL DEFAULT 0.0,
                data_vencimento TEXT,
                status TEXT DEFAULT 'Pendente',
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """,
            
            # 8. Contratos Gerados
            """
            CREATE TABLE IF NOT EXISTS contratos (
                id TEXT PRIMARY KEY,
                evento_id TEXT UNIQUE REFERENCES eventos(id) ON DELETE CASCADE,
                arquivo_url TEXT,
                gerado_em TEXT
            );
            """,
            
            # 9. Formulários de Música
            """
            CREATE TABLE IF NOT EXISTS formulario_som (
                id TEXT PRIMARY KEY,
                evento_id TEXT UNIQUE REFERENCES eventos(id) ON DELETE CASCADE,
                respostas_json TEXT,
                atualizado_em TEXT
            );
            """,
            
            # 10. FILA DE SINCRONIZAÇÃO
            """
            CREATE TABLE IF NOT EXISTS sync_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tabela TEXT NOT NULL,
                registro_id TEXT NOT NULL,
                acao TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );
            """,

            # 11. SESSÃO LOCAL (NÃO SINCRONIZADA COM O SUPABASE)
            """
            CREATE TABLE IF NOT EXISTS sessao_local (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                email TEXT,
                access_token TEXT,
                refresh_token TEXT,
                atualizado_em TEXT
            );
            """,

            # 12. DESPESAS GERAIS (FORA DE EVENTOS)
            """
            CREATE TABLE IF NOT EXISTS despesas_gerais (
                id TEXT PRIMARY KEY,
                descricao TEXT NOT NULL,
                categoria TEXT DEFAULT 'Outros',
                valor REAL NOT NULL DEFAULT 0.0,
                data_despesa TEXT NOT NULL,
                observacao TEXT DEFAULT '',
                updated_at TEXT,
                deleted INTEGER DEFAULT 0
            );
            """
        ]
        
        for query in queries:
            self.conn.execute(query)

        # --- MIGRAÇÕES AUTOMÁTICAS ---
        # Garante que a coluna valor_aluguel exista em bancos antigos
        try:
            self.conn.execute("ALTER TABLE inventario ADD COLUMN valor_aluguel REAL DEFAULT 0.0")
        except sqlite3.OperationalError:
            pass # A coluna já existe, não faz nada

        try:
            self.conn.execute("ALTER TABLE eventos ADD COLUMN valor_adicional REAL DEFAULT 0.0")
        except sqlite3.OperationalError:
            pass

        try:
            self.conn.execute("ALTER TABLE itens_do_evento ADD COLUMN status_entrega TEXT DEFAULT 'Pendente'")
        except sqlite3.OperationalError:
            pass

        try:
            self.conn.execute("ALTER TABLE itens_do_evento ADD COLUMN observacao_devolucao TEXT DEFAULT ''")
        except sqlite3.OperationalError:
            pass

        for col_sql in (
            "ALTER TABLE eventos ADD COLUMN qtd_ajudantes INTEGER DEFAULT 0",
            "ALTER TABLE eventos ADD COLUMN qtd_recepcionistas INTEGER DEFAULT 0",
            "ALTER TABLE eventos ADD COLUMN horario_chegada_equipe TEXT DEFAULT ''",
            "ALTER TABLE eventos ADD COLUMN observacoes_montagem TEXT DEFAULT ''",
        ):
            try:
                self.conn.execute(col_sql)
            except sqlite3.OperationalError:
                pass

    def gerar_uuid(self):
        return str(uuid.uuid4())

    def agora(self):
        return datetime.now().isoformat()

    def registrar_sync(self, tabela, registro_id, acao):
        query = "INSERT INTO sync_queue (tabela, registro_id, acao, timestamp) VALUES (?, ?, ?, ?)"
        self.conn.execute(query, (tabela, registro_id, acao, self.agora()))

    def contar_pendentes_sync(self) -> int:
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM sync_queue")
        row = cursor.fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    # --- SESSÃO LOCAL (LOGIN PERSISTENTE) ---
    def salvar_sessao(self, email, access_token, refresh_token):
        agora = self.agora()
        query = """
            INSERT OR REPLACE INTO sessao_local (id, email, access_token, refresh_token, atualizado_em)
            VALUES (1, ?, ?, ?, ?)
        """
        self.conn.execute(query, (email or "", access_token or "", refresh_token or "", agora))

    def obter_sessao(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM sessao_local WHERE id = 1")
        row = cursor.fetchone()
        return dict(row) if row else None

    def limpar_sessao(self):
        self.conn.execute("DELETE FROM sessao_local")

    # --- DESPESAS GERAIS ---
    def adicionar_despesa_geral(self, descricao, categoria, valor, data_despesa, observacao=""):
        novo_id = self.gerar_uuid()
        agora = self.agora()
        query = """
            INSERT INTO despesas_gerais
            (id, descricao, categoria, valor, data_despesa, observacao, updated_at, deleted)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        """
        self.conn.execute(
            query,
            (
                novo_id,
                (descricao or "").strip(),
                (categoria or "Outros").strip(),
                float(valor or 0.0),
                (data_despesa or "").strip(),
                (observacao or "").strip(),
                agora,
            ),
        )
        self.registrar_sync("despesas_gerais", novo_id, "INSERT")
        return novo_id

    def listar_despesas_gerais(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM despesas_gerais WHERE deleted = 0 ORDER BY data_despesa DESC, updated_at DESC"
        )
        return [dict(linha) for linha in cursor.fetchall()]

    def atualizar_despesa_geral(self, despesa_id, descricao, categoria, valor, data_despesa, observacao=""):
        agora = self.agora()
        query = """
            UPDATE despesas_gerais
            SET descricao = ?, categoria = ?, valor = ?, data_despesa = ?, observacao = ?, updated_at = ?
            WHERE id = ?
        """
        self.conn.execute(
            query,
            (
                (descricao or "").strip(),
                (categoria or "Outros").strip(),
                float(valor or 0.0),
                (data_despesa or "").strip(),
                (observacao or "").strip(),
                agora,
                despesa_id,
            ),
        )
        self.registrar_sync("despesas_gerais", despesa_id, "UPDATE")

    def excluir_despesa_geral(self, despesa_id):
        agora = self.agora()
        self.conn.execute(
            "UPDATE despesas_gerais SET deleted = 1, updated_at = ? WHERE id = ?",
            (agora, despesa_id),
        )
        self.registrar_sync("despesas_gerais", despesa_id, "DELETE")

    # --- CLIENTES ---
    def salvar_cliente(self, dados_cliente):
        novo_id = dados_cliente.get('id') or self.gerar_uuid()
        agora = self.agora()
        query = """
            INSERT OR REPLACE INTO clientes 
            (id, nome_completo, cpf, telefone, email, endereco_rua, endereco_numero, endereco_bairro, endereco_cidade, updated_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        valores = (
            novo_id, dados_cliente['nome_completo'], dados_cliente.get('cpf', ''),
            dados_cliente.get('telefone', ''), dados_cliente.get('email', ''),
            dados_cliente.get('endereco_rua', ''), dados_cliente.get('endereco_numero', ''),
            dados_cliente.get('endereco_bairro', ''), dados_cliente.get('endereco_cidade', 'Timóteo'),
            agora
        )
        self.conn.execute(query, valores)
        self.registrar_sync('clientes', novo_id, 'INSERT/UPDATE')
        return novo_id

    def obter_clientes(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM clientes WHERE deleted = 0 ORDER BY nome_completo ASC")
        return [dict(linha) for linha in cursor.fetchall()]

    # --- EVENTOS ---
    def obter_eventos(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT e.*, c.nome_completo as cliente_nome, t.nome as tipo_nome
            FROM eventos e
            LEFT JOIN clientes c ON e.cliente_id = c.id
            LEFT JOIN tipos_evento t ON e.tipo_evento_id = t.id
            WHERE e.deleted = 0
            ORDER BY e.data_evento ASC
        """
        cursor.execute(query)
        return [dict(linha) for linha in cursor.fetchall()]

    def obter_eventos_por_cliente(self, cliente_id):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT
                e.*,
                t.nome AS tipo_nome,
                COALESCE(f.status, 'Pendente') AS status_financeiro,
                COALESCE(f.valor_recebido, 0.0) AS valor_recebido
            FROM eventos e
            LEFT JOIN tipos_evento t ON e.tipo_evento_id = t.id
            LEFT JOIN financeiro f ON f.evento_id = e.id
            WHERE e.cliente_id = ? AND e.deleted = 0
            ORDER BY e.data_evento DESC
        """
        cursor.execute(query, (cliente_id,))
        return [dict(linha) for linha in cursor.fetchall()]

    def salvar_evento(self, dados_evento):
        novo_id = dados_evento.get('id') or self.gerar_uuid()
        agora = self.agora()
        query = """
            INSERT OR REPLACE INTO eventos 
            (id, cliente_id, tipo_evento_id, data_evento, data_desmontagem, status, 
             endereco_rua, endereco_numero, endereco_bairro, endereco_cidade, 
             valor_total, forma_pagamento, horas_antecedencia, updated_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        valores = (
            novo_id, dados_evento['cliente_id'], dados_evento['tipo_evento_id'],
            dados_evento.get('data_evento', ''), dados_evento.get('data_desmontagem', ''),
            dados_evento.get('status', 'Orçamento'), dados_evento.get('endereco_rua', ''),
            dados_evento.get('endereco_numero', ''), dados_evento.get('endereco_bairro', ''),
            dados_evento.get('endereco_cidade', 'Timóteo'), float(dados_evento.get('valor_total', 0.0)),
            dados_evento.get('forma_pagamento', 'Pix'), int(dados_evento.get('horas_antecedencia', 2)),
            agora
        )
        self.conn.execute(query, valores)
        self.registrar_sync('eventos', novo_id, 'INSERT/UPDATE')
        
        # Cria o registro financeiro inicial automaticamente
        self.conn.execute("""
            INSERT OR IGNORE INTO financeiro (id, evento_id, valor_recebido, despesas, status, updated_at)
            VALUES (?, ?, 0, 0, 'Pendente', ?)
        """, (self.gerar_uuid(), novo_id, agora))
        
        return novo_id

    def duplicar_evento(self, evento_origem_id, novo_cliente_id, nova_data_evento, novo_local=None):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()

        cursor.execute("SELECT * FROM eventos WHERE id = ?", (evento_origem_id,))
        origem = cursor.fetchone()
        if not origem:
            raise ValueError("Evento original não encontrado.")
        origem = dict(origem)

        cursor.execute(
            "SELECT * FROM itens_do_evento WHERE evento_id = ? AND deleted = 0",
            (evento_origem_id,),
        )
        itens_origem = [dict(r) for r in cursor.fetchall()]

        novo_evento_id = str(uuid.uuid4())
        agora = self.agora()

        novo_local_limpo = (novo_local or "").strip() if novo_local is not None else ""
        if novo_local_limpo:
            end_rua = novo_local_limpo
            end_num = ""
            end_bairro = ""
            end_cidade = origem.get("endereco_cidade") or "Timóteo"
        else:
            end_rua = origem.get("endereco_rua") or ""
            end_num = origem.get("endereco_numero") or ""
            end_bairro = origem.get("endereco_bairro") or ""
            end_cidade = origem.get("endereco_cidade") or "Timóteo"

        self.conn.execute(
            """
            INSERT INTO eventos (
                id, cliente_id, tipo_evento_id, data_evento, data_desmontagem, status,
                endereco_rua, endereco_numero, endereco_bairro, endereco_cidade,
                valor_total, valor_adicional, forma_pagamento, horas_antecedencia,
                updated_at, deleted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                novo_evento_id,
                novo_cliente_id,
                origem.get("tipo_evento_id"),
                nova_data_evento,
                "",
                "Orçamento",
                end_rua,
                end_num,
                end_bairro,
                end_cidade,
                float(origem.get("valor_total") or 0.0),
                float(origem.get("valor_adicional") or 0.0),
                origem.get("forma_pagamento") or "Pix",
                int(origem.get("horas_antecedencia") or 2),
                agora,
            ),
        )
        self.registrar_sync("eventos", novo_evento_id, "INSERT")

        # Cria o registro financeiro correspondente
        novo_fin_id = str(uuid.uuid4())
        self.conn.execute(
            """
            INSERT INTO financeiro (id, evento_id, valor_recebido, despesas, status, updated_at, deleted)
            VALUES (?, ?, 0.0, 0.0, 'Pendente', ?, 0)
            """,
            (novo_fin_id, novo_evento_id, agora),
        )
        self.registrar_sync("financeiro", novo_fin_id, "INSERT")

        # Copia todos os itens e kits do evento original com checklist resetado
        for item in itens_origem:
            novo_item_ev_id = str(uuid.uuid4())
            self.conn.execute(
                """
                INSERT INTO itens_do_evento (
                    id, evento_id, item_id, quantidade_alugada,
                    status_entrega, observacao_devolucao, updated_at, deleted
                ) VALUES (?, ?, ?, ?, 'Pendente', '', ?, 0)
                """,
                (
                    novo_item_ev_id,
                    novo_evento_id,
                    item["item_id"],
                    int(item.get("quantidade_alugada") or 1),
                    agora,
                ),
            )
            self.registrar_sync("itens_do_evento", novo_item_ev_id, "INSERT")

        return novo_evento_id

    def obter_tipos_evento(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM tipos_evento WHERE deleted = 0 ORDER BY nome")
        tipos = [dict(linha) for linha in cursor.fetchall()]
        
        if not tipos:
            tipos_padrao = ["Casamento", "15 Anos", "Aniversário", "Chá de Bebê", "Formatura", "Outros"]
            for t in tipos_padrao:
                self.conn.execute("INSERT INTO tipos_evento (id, nome, updated_at) VALUES (?, ?, ?)", 
                                  (self.gerar_uuid(), t, self.agora()))
            cursor.execute("SELECT * FROM tipos_evento WHERE deleted = 0 ORDER BY nome")
            tipos = [dict(linha) for linha in cursor.fetchall()]
            
        return tipos

    # --- INVENTÁRIO ---
    def obter_inventario(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM inventario WHERE deleted = 0 ORDER BY nome_item ASC")
        return [dict(linha) for linha in cursor.fetchall()]

    def salvar_inventario(self, dados_item):
        novo_id = dados_item.get('id') or self.gerar_uuid()
        agora = self.agora()
        query = """
            INSERT OR REPLACE INTO inventario 
            (id, nome_item, categoria, quantidade_total, status_conservacao, is_kit, valor_aluguel, foto_url, updated_at) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        valores = (
            novo_id, dados_item['nome_item'], dados_item.get('categoria', 'Geral'),
            int(dados_item.get('quantidade_total', 1)), dados_item.get('status_conservacao', 'Normal'),
            1 if dados_item.get('is_kit') else 0, float(dados_item.get('valor_aluguel', 0.0)),
            dados_item.get('foto_url', ''), agora
        )
        self.conn.execute(query, valores)
        self.registrar_sync('inventario', novo_id, 'INSERT/UPDATE')
        return novo_id

    # --- ITENS DO EVENTO E DISPONIBILIDADE ---
    def obter_itens_evento(self, evento_id):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT
                ite.id,
                ite.item_id,
                ite.quantidade_alugada,
                COALESCE(ite.status_entrega, 'Pendente') AS status_entrega,
                COALESCE(ite.observacao_devolucao, '') AS observacao_devolucao,
                i.nome_item,
                i.is_kit,
                i.valor_aluguel,
                i.foto_url
            FROM itens_do_evento ite
            JOIN inventario i ON ite.item_id = i.id
            WHERE ite.evento_id = ? AND ite.deleted = 0
        """
        cursor.execute(query, (evento_id,))
        itens = [dict(linha) for linha in cursor.fetchall()]

        # Para cada item, verifica se é um Kit e busca a composição
        for item in itens:
            if item['is_kit'] == 1:
                query_comp = """
                    SELECT kc.quantidade, i.nome_item
                    FROM kit_composicao kc
                    JOIN inventario i ON kc.item_id = i.id
                    WHERE kc.kit_id = ? AND i.deleted = 0
                """
                cursor.execute(query_comp, (item['item_id'],))
                item['composicao'] = [dict(linha) for linha in cursor.fetchall()]
            else:
                item['composicao'] = []

        return itens

    def verificar_disponibilidade(self, item_id, evento_id, data_inicio, data_fim, qtd_solicitada):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        
        cursor.execute("SELECT quantidade_total FROM inventario WHERE id = ?", (item_id,))
        item = cursor.fetchone()
        if not item:
            return False, "Item não encontrado no inventário."
        
        total_disponivel = item['quantidade_total']

        query_alugado = """
            SELECT SUM(ite.quantidade_alugada) as total_alugado
            FROM itens_do_evento ite
            JOIN eventos e ON ite.evento_id = e.id
            WHERE ite.item_id = ? 
              AND ite.deleted = 0 
              AND e.deleted = 0
              AND (
                  e.id = ? 
                  OR (
                      substr(e.data_evento, 1, 10) <= substr(?, 1, 10)
                      AND substr(COALESCE(NULLIF(e.data_desmontagem, ''), e.data_evento), 1, 10) >= substr(?, 1, 10)
                  )
              )
        """
        
        data_ini_str = data_inicio[:10]
        data_fim_str = data_fim[:10] if data_fim else data_ini_str
        
        cursor.execute(query_alugado, (item_id, evento_id, data_fim_str, data_ini_str))
        alugado = cursor.fetchone()
        total_alugado = alugado['total_alugado'] if alugado['total_alugado'] else 0

        total_apos_operacao = total_alugado + qtd_solicitada

        if total_apos_operacao > total_disponivel:
            disponivel_agora = total_disponivel - total_alugado
            return False, f"Indisponível! Restam apenas {disponivel_agora} unidades livres para esta data."
        
        return True, "Disponível!"

    def adicionar_item_evento(self, evento_id, item_id, quantidade):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        
        cursor.execute("SELECT id, quantidade_alugada FROM itens_do_evento WHERE evento_id = ? AND item_id = ? AND deleted = 0", (evento_id, item_id))
        existente = cursor.fetchone()
        
        agora = self.agora()
        
        if existente:
            nova_qtd = existente['quantidade_alugada'] + quantidade
            query = "UPDATE itens_do_evento SET quantidade_alugada = ?, updated_at = ? WHERE id = ?"
            self.conn.execute(query, (nova_qtd, agora, existente['id']))
            self.registrar_sync('itens_do_evento', existente['id'], 'UPDATE')
        else:
            novo_id = self.gerar_uuid()
            query = """
                INSERT INTO itens_do_evento (id, evento_id, item_id, quantidade_alugada, updated_at)
                VALUES (?, ?, ?, ?, ?)
            """
            self.conn.execute(query, (novo_id, evento_id, item_id, quantidade, agora))
            self.registrar_sync('itens_do_evento', novo_id, 'INSERT')

    def remover_item_evento(self, item_evento_id):
        agora = self.agora()
        query = "UPDATE itens_do_evento SET deleted = 1, updated_at = ? WHERE id = ?"
        self.conn.execute(query, (agora, item_evento_id))
        self.registrar_sync('itens_do_evento', item_evento_id, 'DELETE')

    def atualizar_status_item_evento(self, item_evento_id, status_entrega, observacao=""):
        agora = self.agora()
        query = """
            UPDATE itens_do_evento
            SET status_entrega = ?, observacao_devolucao = ?, updated_at = ?
            WHERE id = ?
        """
        self.conn.execute(query, (status_entrega, (observacao or "").strip(), agora, item_evento_id))
        self.registrar_sync('itens_do_evento', item_evento_id, 'UPDATE')

    # --- FINANCEIRO ---
    def obter_financeiro(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT 
                f.id as financeiro_id, f.evento_id, f.valor_recebido, f.despesas, f.status,
                e.valor_total, e.tipo_evento_id, e.data_evento,
                c.nome_completo as cliente_nome
            FROM financeiro f
            JOIN eventos e ON f.evento_id = e.id
            LEFT JOIN clientes c ON e.cliente_id = c.id
            WHERE e.deleted = 0
            ORDER BY e.data_evento ASC
        """
        cursor.execute(query)
        return [dict(linha) for linha in cursor.fetchall()]

    def atualizar_financeiro(self, evento_id, valor_recebido, despesas):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        
        cursor.execute("SELECT valor_total FROM eventos WHERE id = ?", (evento_id,))
        evento = cursor.fetchone()
        valor_total = evento['valor_total'] if evento and evento['valor_total'] else 0
        
        if valor_recebido <= 0:
            novo_status = 'Pendente'
        elif valor_recebido >= valor_total:
            novo_status = 'Quitado'
        else:
            novo_status = 'Parcial'

        agora = self.agora()
        query = """
            UPDATE financeiro 
            SET valor_recebido = ?, despesas = ?, status = ?, updated_at = ?
            WHERE evento_id = ?
        """
        self.conn.execute(query, (valor_recebido, despesas, novo_status, agora, evento_id))
        self.registrar_sync('financeiro', evento_id, 'UPDATE')

        # --- FORMULÁRIO DE MÚSICAS ---
    def obter_formulario_som(self, evento_id):
        """Busca as respostas do formulário de um evento. Retorna None se não existir."""
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM formulario_som WHERE evento_id = ?", (evento_id,))
        linha = cursor.fetchone()
        return dict(linha) if linha else None

    def salvar_formulario_som(self, evento_id, respostas_json):
        """Salva ou atualiza o formulário de músicas."""
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        
        cursor.execute("SELECT id FROM formulario_som WHERE evento_id = ?", (evento_id,))
        existente = cursor.fetchone()
        
        agora = self.agora()
        
        if existente:
            query = "UPDATE formulario_som SET respostas_json = ?, atualizado_em = ? WHERE evento_id = ?"
            self.conn.execute(query, (respostas_json, agora, evento_id))
            self.registrar_sync('formulario_som', existente['id'], 'UPDATE')
        else:
            novo_id = self.gerar_uuid()
            query = "INSERT INTO formulario_som (id, evento_id, respostas_json, atualizado_em) VALUES (?, ?, ?, ?)"
            self.conn.execute(query, (novo_id, evento_id, respostas_json, agora))
            self.registrar_sync('formulario_som', novo_id, 'INSERT')

        # --- EXCLUSÃO (SOFT DELETE) ---
    def deletar_cliente(self, cliente_id):
        agora = self.agora()
        self.conn.execute("UPDATE clientes SET deleted = 1, updated_at = ? WHERE id = ?", (agora, cliente_id))
        self.registrar_sync('clientes', cliente_id, 'DELETE')

    def deletar_evento(self, evento_id):
        agora = self.agora()
        self.conn.execute("UPDATE eventos SET deleted = 1, updated_at = ? WHERE id = ?", (agora, evento_id))
        self.registrar_sync('eventos', evento_id, 'DELETE')

        # --- CÁLCULOS DE VALORES DO EVENTO ---
    def calcular_valores_evento(self, evento_id):
        """Calcula o valor dos itens, o adicional e o total final."""
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        
        # 1. Soma o valor de todos os itens do evento
        query_itens = """
            SELECT SUM(i.valor_aluguel * ite.quantidade_alugada) as total_itens
            FROM itens_do_evento ite
            JOIN inventario i ON ite.item_id = i.id
            WHERE ite.evento_id = ? AND ite.deleted = 0
        """
        cursor.execute(query_itens, (evento_id,))
        resultado = cursor.fetchone()
        total_itens = resultado['total_itens'] if resultado['total_itens'] else 0.0

        # 2. Pega o valor adicional cadastrado no evento
        cursor.execute("SELECT valor_adicional FROM eventos WHERE id = ?", (evento_id,))
        evento = cursor.fetchone()
        valor_adicional = evento['valor_adicional'] if evento and evento['valor_adicional'] else 0.0

        total_final = total_itens + valor_adicional
        return total_itens, valor_adicional, total_final

    def atualizar_valor_evento(self, evento_id):
        """Recalcula e salva o valor total no banco de dados."""
        total_itens, valor_adicional, total_final = self.calcular_valores_evento(evento_id)
        
        agora = self.agora()
        self.conn.execute(
            "UPDATE eventos SET valor_total = ?, updated_at = ? WHERE id = ?", 
            (total_final, agora, evento_id)
        )
        self.registrar_sync('eventos', evento_id, 'UPDATE')
        return total_itens, valor_adicional, total_final

    def atualizar_equipe_evento(
        self,
        evento_id,
        qtd_ajudantes,
        qtd_recepcionistas,
        horario_chegada_equipe="",
        observacoes_montagem="",
    ):
        agora = self.agora()
        self.conn.execute(
            """
            UPDATE eventos
            SET qtd_ajudantes = ?,
                qtd_recepcionistas = ?,
                horario_chegada_equipe = ?,
                observacoes_montagem = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                int(qtd_ajudantes or 0),
                int(qtd_recepcionistas or 0),
                (horario_chegada_equipe or "").strip(),
                (observacoes_montagem or "").strip(),
                agora,
                evento_id,
            ),
        )
        self.registrar_sync("eventos", evento_id, "UPDATE")

        # --- MÓDULO DE KITS ---
    def salvar_composicao_kit(self, kit_id, itens_composicao):
        """Salva a lista de móveis que compõem o kit."""
        # Limpa a composição antiga
        self.conn.execute("DELETE FROM kit_composicao WHERE kit_id = ?", (kit_id,))
        
        for item in itens_composicao:
            comp_id = self.gerar_uuid()
            self.conn.execute(
                "INSERT INTO kit_composicao (id, kit_id, item_id, quantidade) VALUES (?, ?, ?, ?)",
                (comp_id, kit_id, item['item_id'], item['quantidade'])
            )
        self.registrar_sync('kit_composicao', kit_id, 'UPDATE')

    def obter_composicao_kit(self, kit_id):
        """Retorna os itens que compõem um kit e seus valores."""
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT kc.item_id, kc.quantidade, i.nome_item, i.valor_aluguel
            FROM kit_composicao kc
            JOIN inventario i ON kc.item_id = i.id
            WHERE kc.kit_id = ? AND i.deleted = 0
        """
        cursor.execute(query, (kit_id,))
        return [dict(linha) for linha in cursor.fetchall()]

    def obter_moveis_para_kit(self):
        """Retorna apenas itens normais (que não são kits) para montar a composição."""
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM inventario WHERE is_kit = 0 AND deleted = 0 ORDER BY nome_item")
        return [dict(linha) for linha in cursor.fetchall()]

    def deletar_inventario(self, item_id):
        agora = self.agora()
        self.conn.execute("UPDATE inventario SET deleted = 1, updated_at = ? WHERE id = ?", (agora, item_id))
        self.registrar_sync('inventario', item_id, 'DELETE')

    # --- CONTRATOS ---
    def salvar_contrato(self, evento_id, arquivo_url):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        cursor.execute("SELECT id FROM contratos WHERE evento_id = ?", (evento_id,))
        existente = cursor.fetchone()

        contrato_id = existente['id'] if existente else self.gerar_uuid()
        agora = self.agora()
        query = """
            INSERT OR REPLACE INTO contratos (id, evento_id, arquivo_url, gerado_em)
            VALUES (?, ?, ?, ?)
        """
        self.conn.execute(query, (contrato_id, evento_id, arquivo_url, agora))
        self.registrar_sync('contratos', contrato_id, 'INSERT/UPDATE')
        return contrato_id

    def obter_contratos(self):
        self.conn.row_factory = sqlite3.Row
        cursor = self.conn.cursor()
        query = """
            SELECT
                ct.id AS contrato_id,
                ct.evento_id,
                ct.arquivo_url,
                ct.gerado_em,
                e.data_evento,
                e.valor_total,
                c.nome_completo AS cliente_nome,
                t.nome AS tipo_nome
            FROM contratos ct
            JOIN eventos e ON ct.evento_id = e.id
            LEFT JOIN clientes c ON e.cliente_id = c.id
            LEFT JOIN tipos_evento t ON e.tipo_evento_id = t.id
            WHERE e.deleted = 0
            ORDER BY ct.gerado_em DESC
        """
        cursor.execute(query)
        return [dict(linha) for linha in cursor.fetchall()]

    def deletar_contrato(self, contrato_id):
        self.conn.execute("DELETE FROM contratos WHERE id = ?", (contrato_id,))
        self.registrar_sync('contratos', contrato_id, 'DELETE')

    def fechar_conexao(self):
        self.conn.close()