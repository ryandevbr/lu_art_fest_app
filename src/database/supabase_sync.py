import threading
import time
import socket
import traceback
from supabase import create_client, Client
import os
import sqlite3
from src.utils.cloudinary_uploader import upload_foto

# Tenta carregar o .env, mas ignora se estiver no Android
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

class SupabaseSync:
    def __init__(self, db_manager, supabase_client=None):
        if supabase_client is not None:
            self.supabase = supabase_client
        else:
            # Usa os valores do .env (se existirem) ou os valores embutidos
            url = os.getenv("SUPABASE_URL", "https://ajmhcuejltjplcmrepud.supabase.co")
            key = os.getenv("SUPABASE_KEY", "sb_publishable_GMgIU-POKLmxI4B8nfS2zg_wG433qUS")
            self.supabase = create_client(url, key)
        self.db = db_manager
        self.sincronizando = False
        self.erros = []
        self.eh_erro_rede = False

    @staticmethod
    def _classificar_erro_rede(exc: Exception) -> bool:
        """Identifica se a exceção indica falta de conexão/rede/timeout."""
        if isinstance(exc, (ConnectionError, TimeoutError, socket.gaierror, OSError)):
            return True
        nome = exc.__class__.__name__.lower()
        msg = str(exc).lower()
        palavras_rede = (
            "connecterror",
            "connecttimeout",
            "readtimeout",
            "networkerror",
            "name or service not known",
            "getaddrinfo failed",
            "failed to establish a new connection",
            "temporary failure in name resolution",
            "nodename nor servname",
            "connection refused",
            "connection reset",
            "timed out",
            "unreachable",
        )
        return any(p in nome or p in msg for p in palavras_rede)

    def _registrar_erro(self, contexto: str, exc: Exception):
        if self._classificar_erro_rede(exc):
            self.eh_erro_rede = True
        texto = f"[{contexto}] {exc.__class__.__name__}: {str(exc).strip()}"
        self.erros.append(texto)
        print(f"[SYNC ERRO] {texto}")
        traceback.print_exc()

    def ultimo_erro_resumido(self, max_len: int = 140) -> str:
        if not self.erros:
            return ""
        msg = " ".join(self.erros[0].split())
        if len(msg) > max_len:
            msg = msg[: max_len - 3] + "..."
        return msg

    def definir_sessao(self, access_token: str, refresh_token: str):
        """Aplica os tokens da sessão autenticada no cliente Supabase."""
        if access_token and refresh_token:
            self.supabase.auth.set_session(access_token, refresh_token)

    def esta_autenticado(self) -> bool:
        """Verifica se há um usuário autenticado; tenta restaurar da sessao_local se necessário."""
        try:
            sessao = self.supabase.auth.get_session()
            if sessao and getattr(sessao, "access_token", None):
                return True
        except Exception as e:
            print(f"[SYNC AUTH AVISO] Não foi possível verificar sessão: {e}")

        # Fallback: tenta restaurar a sessão salva no SQLite local (ex: app abriu offline)
        try:
            sessao_local = self.db.obter_sessao()
        except Exception:
            sessao_local = None

        if sessao_local and sessao_local.get("access_token") and sessao_local.get("refresh_token"):
            try:
                res = self.supabase.auth.set_session(
                    sessao_local["access_token"],
                    sessao_local["refresh_token"],
                )
                nova_sessao = getattr(res, "session", None)
                if nova_sessao and getattr(nova_sessao, "access_token", None):
                    self.db.salvar_sessao(
                        sessao_local.get("email", ""),
                        nova_sessao.access_token,
                        nova_sessao.refresh_token or sessao_local["refresh_token"],
                    )
                    return True
                # Verifica novamente após set_session
                sessao_atual = self.supabase.auth.get_session()
                return bool(sessao_atual and getattr(sessao_atual, "access_token", None))
            except Exception as ex:
                self._registrar_erro("AUTH set_session", ex)
                return False

        return False

    def formatar_dados_para_nuvem(self, dados):
        novos_dados = {}
        for k, v in dados.items():
            if k in ['deleted', 'is_kit']:
                novos_dados[k] = bool(v)
            else:
                novos_dados[k] = v
        return novos_dados

    def push_tabela(self, tabela):
        cursor = self.db.conn.cursor()
        cursor.row_factory = sqlite3.Row

        # Propaga exclusões definitivas pendentes na fila (ex: contratos)
        erro_delete_contratos = False
        if tabela == 'contratos':
            try:
                cursor.execute(
                    "SELECT registro_id FROM sync_queue WHERE tabela = 'contratos' AND acao = 'DELETE'"
                )
                deletados = cursor.fetchall()
                for row_del in deletados:
                    self.supabase.table('contratos').delete().eq('id', row_del['registro_id']).execute()
            except Exception as e:
                erro_delete_contratos = True
                self._registrar_erro("DELETE contratos", e)

        try:
            cursor.execute(f"SELECT * FROM {tabela}")
            linhas = cursor.fetchall()
        except Exception as e:
            self._registrar_erro(f"SQLite ler {tabela}", e)
            return False
        
        if not linhas:
            if not erro_delete_contratos:
                try:
                    self.db.conn.execute("DELETE FROM sync_queue WHERE tabela = ?", (tabela,))
                except Exception:
                    pass
                return True
            return False

        dados_formatados = []
        for linha in linhas:
            dados = dict(linha)
            if tabela == 'inventario':
                foto_url = dados.get('foto_url') or ''
                if foto_url and not foto_url.startswith('http') and os.path.exists(foto_url):
                    try:
                        url_nuvem = upload_foto(foto_url)
                        if url_nuvem:
                            dados['foto_url'] = url_nuvem
                            self.db.conn.execute(
                                "UPDATE inventario SET foto_url = ? WHERE id = ?",
                                (url_nuvem, dados['id'])
                            )
                            print(f"[SYNC FOTO] Foto pendente enviada para o item {dados['id']}.")
                    except Exception as e:
                        print(f"[SYNC FOTO ERRO] Mantendo foto local do item {dados['id']}: {e}")
            elif tabela == 'contratos':
                arquivo_url = dados.get('arquivo_url') or ''
                if arquivo_url and not arquivo_url.startswith('http') and os.path.exists(arquivo_url):
                    try:
                        nome_storage = os.path.basename(arquivo_url)
                        with open(arquivo_url, "rb") as f:
                            conteudo_pdf = f.read()
                        self.supabase.storage.from_("contratos").upload(
                            path=nome_storage,
                            file=conteudo_pdf,
                            file_options={"content-type": "application/pdf", "upsert": "true"},
                        )
                        url_publica = self.supabase.storage.from_("contratos").get_public_url(nome_storage)
                        if url_publica:
                            dados['arquivo_url'] = url_publica
                            self.db.conn.execute(
                                "UPDATE contratos SET arquivo_url = ? WHERE id = ?",
                                (url_publica, dados['id'])
                            )
                            print(f"[SYNC CONTRATO] PDF pendente enviado para contrato {dados['id']}.")
                    except Exception as e:
                        print(f"[SYNC CONTRATO ERRO] Mantendo caminho local do contrato {dados['id']}: {e}")
            if tabela == 'eventos':
                if 'valor_adicional' not in dados or dados.get('valor_adicional') is None:
                    dados['valor_adicional'] = 0.0
                if dados.get('qtd_ajudantes') is None:
                    dados['qtd_ajudantes'] = 0
                if dados.get('qtd_recepcionistas') is None:
                    dados['qtd_recepcionistas'] = 0
                if dados.get('horario_chegada_equipe') is None:
                    dados['horario_chegada_equipe'] = ''
                if dados.get('observacoes_montagem') is None:
                    dados['observacoes_montagem'] = ''
            elif tabela == 'itens_do_evento':
                if not dados.get('status_entrega'):
                    dados['status_entrega'] = 'Pendente'
                if dados.get('observacao_devolucao') is None:
                    dados['observacao_devolucao'] = ''
            dados_formatados.append(self.formatar_dados_para_nuvem(dados))

        try:
            self.supabase.table(tabela).upsert(dados_formatados).execute()
            print(f"[SYNC PUSH] '{tabela}' enviado ({len(dados_formatados)} registros).")
            # Limpa da sync_queue apenas a tabela que foi enviada com sucesso
            if not erro_delete_contratos:
                try:
                    self.db.conn.execute("DELETE FROM sync_queue WHERE tabela = ?", (tabela,))
                except Exception:
                    pass
            return not erro_delete_contratos
        except Exception as e:
            self._registrar_erro(f"PUSH {tabela}", e)
            return False

    def pull_tabela(self, tabela):
        """Baixa os dados da nuvem e insere/substitui no SQLite local."""
        try:
            response = self.supabase.table(tabela).select("*").execute()
            dados = response.data
            if not dados:
                return

            cursor = self.db.conn.cursor()
            cursor.row_factory = sqlite3.Row
            
            for row in dados:
                # PROTEÇÃO: Verifica se este registro está na fila de sync local (alteração pendente)
                cursor.execute("SELECT id FROM sync_queue WHERE tabela = ? AND registro_id = ?", (tabela, row['id']))
                pendente = cursor.fetchone()
                
                if pendente:
                    # Se tem alteração local pendente, a nuvem NÃO sobrescreve o dado local.
                    continue

                # Converte booleanos do PostgreSQL para 0/1 do SQLite
                for k, v in row.items():
                    if isinstance(v, bool):
                        row[k] = 1 if v else 0
                    elif v is None:
                        row[k] = None

                if tabela == 'eventos':
                    if row.get('qtd_ajudantes') is None:
                        row['qtd_ajudantes'] = 0
                    if row.get('qtd_recepcionistas') is None:
                        row['qtd_recepcionistas'] = 0
                    if row.get('horario_chegada_equipe') is None:
                        row['horario_chegada_equipe'] = ''
                    if row.get('observacoes_montagem') is None:
                        row['observacoes_montagem'] = ''
                elif tabela == 'itens_do_evento':
                    if not row.get('status_entrega'):
                        row['status_entrega'] = 'Pendente'
                    if row.get('observacao_devolucao') is None:
                        row['observacao_devolucao'] = ''
                
                colunas = ', '.join(row.keys())
                placeholders = ', '.join(['?'] * len(row))
                
                query = f"INSERT OR REPLACE INTO {tabela} ({colunas}) VALUES ({placeholders})"
                cursor.execute(query, list(row.values()))
                
            print(f"[SYNC PULL] '{tabela}' recebido ({len(dados)} registros).")
            return True
        except Exception as e:
            self._registrar_erro(f"PULL {tabela}", e)
            return False

    def iniciar_sincronizacao(self) -> bool:
        if self.sincronizando:
            return True
        self.erros = []
        self.eh_erro_rede = False
        if not self.esta_autenticado():
            self.erros.append("Usuário não autenticado (sessão ausente).")
            print("[SYNC AVISO] Nenhum usuário autenticado. Sincronização ignorada (RLS ativo).")
            return False
        self.sincronizando = True
        sucesso_total = True
        print("\n=== INICIANDO SINCRONIZAÇÃO ===")
        
        tabelas_pai = ['clientes', 'tipos_evento', 'inventario', 'despesas_gerais']
        tabelas_filha = ['eventos', 'kit_composicao', 'itens_do_evento', 'financeiro', 'contratos', 'formulario_som']
        
        # --- 1. BAIXAR DADOS DA NUVEM (PULL PRIMEIRO) ---
        # Se houver algo novo na nuvem, ele baixa para o celular.
        print(">>> BAIXANDO DADOS DA NUVEM (PULL) <<<")
        for tabela in tabelas_pai + tabelas_filha:
            ok = self.pull_tabela(tabela)
            if ok is False:
                sucesso_total = False
            time.sleep(0.2)

        # --- 2. ENVIAR DADOS LOCAIS (PUSH DEPOIS) ---
        # Envia as alterações que o celular fez (cada tabela limpa sua própria entrada na sync_queue ao subir).
        print(">>> ENVIANDO DADOS LOCAIS (PUSH) <<<")
        for tabela in tabelas_pai + tabelas_filha:
            ok = self.push_tabela(tabela)
            if ok is False:
                sucesso_total = False
            time.sleep(0.2)
            
        print("=== SINCRONIZAÇÃO CONCLUÍDA ===\n")
        self.sincronizando = False
        return sucesso_total