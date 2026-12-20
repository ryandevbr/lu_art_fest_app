import flet as ft
import os
import threading
import asyncio
from supabase import create_client, Client

# Flag temporária para desenvolvimento: pular tela de login e ir direto para /home
PULAR_LOGIN = False

# Importações do sistema
from src.views.home_view import HomeView
from src.views.agenda_view import AgendaView
from src.views.eventos_view import EventosView
from src.views.clientes_view import ClientesView
from src.views.inventario_view import InventarioView
from src.views.pegue_e_monte_view import PegueEMonteView
from src.views.musicas_view import MusicasView
from src.views.contratos_view import ContratosView
from src.views.financeiro_view import FinanceiroView
from src.database.sqlite_manager import DatabaseManager
from src.database.supabase_sync import SupabaseSync
from src.utils.theme import (
    ACCENT_LIGHT,
    BG_COLOR,
    CARD_BG,
    CARD_BORDER,
    LOGO_PATH,
    PRIMARY,
    SECONDARY,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)
from src.utils.updater import APP_VERSION, verificar_atualizacao

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://ajmhcuejltjplcmrepud.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "sb_publishable_GMgIU-POKLmxI4B8nfS2zg_wG433qUS")

supabase = None
if SUPABASE_URL and SUPABASE_KEY:
    try:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        print(f"Erro ao conectar ao Supabase: {e}")

# --- TELA DE LOGIN ---
class LoginContent(ft.Container):
    def __init__(self, app_page: ft.Page):
        super().__init__()
        self.main_page = app_page
        self.expand = True
        self.bgcolor = BG_COLOR
        self.alignment = ft.Alignment.CENTER

        self.email_input = ft.TextField(
            label="E-mail",
            width=300,
            prefix_icon=ft.Icons.EMAIL,
            focused_border_color=PRIMARY,
            border_color=CARD_BORDER,
            bgcolor=CARD_BG,
        )
        self.senha_input = ft.TextField(
            label="Senha",
            width=300,
            password=True,
            can_reveal_password=True,
            prefix_icon=ft.Icons.LOCK,
            focused_border_color=PRIMARY,
            border_color=CARD_BORDER,
            bgcolor=CARD_BG,
        )
        self.erro_text = ft.Text("", color=ft.Colors.RED_400, size=12)
        self.btn_login = ft.Button(
            content="Entrar",
            width=300,
            on_click=self.fazer_login,
            bgcolor=PRIMARY,
            color=ft.Colors.WHITE,
        )

        if os.path.exists(LOGO_PATH):
            topo_marca = ft.Image(
                src=os.path.abspath(LOGO_PATH),
                width=180,
                border_radius=12,
                fit=ft.BoxFit.CONTAIN,
            )
        else:
            topo_marca = ft.Icon(ft.Icons.CELEBRATION, size=76, color=PRIMARY)

        self.content = ft.Column(
            [
                topo_marca,
                ft.Text("Lu Art' Fest", size=30, weight=ft.FontWeight.BOLD, color=PRIMARY),
                ft.Text("Gestão de Eventos e Decoração", size=14, color=TEXT_SECONDARY),
                ft.Container(height=24),
                self.email_input,
                self.senha_input,
                self.erro_text,
                ft.Container(height=10),
                self.btn_login,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER,
        )

    def fazer_login(self, e):
        self.erro_text.value = ""
        self.btn_login.content = "Entrando..."
        self.btn_login.disabled = True
        self.main_page.update()

        if not supabase:
            self.erro_text.value = "Falta configurar o .env."
            self.btn_login.content = "Entrar"
            self.btn_login.disabled = False
            self.main_page.update()
            return

        try:
            email_val = (self.email_input.value or "").strip()
            res = supabase.auth.sign_in_with_password({
                "email": email_val,
                "password": self.senha_input.value
            })

            # Persiste a sessão no SQLite local para login automático nas próximas aberturas
            if res and getattr(res, "session", None):
                self.main_page.db.salvar_sessao(
                    email_val,
                    res.session.access_token,
                    res.session.refresh_token,
                )

            # Compartilha a instância autenticada do Supabase com toda a sessão do app
            self.main_page.supabase_client = supabase

            sync_engine = SupabaseSync(self.main_page.db, supabase_client=supabase)
            if res and getattr(res, "session", None):
                sync_engine.definir_sessao(res.session.access_token, res.session.refresh_token)

            threading.Thread(target=sync_engine.iniciar_sincronizacao, daemon=True).start()

            self.main_page.navigate("/home")
            
        except Exception as ex:
            print("Erro de Login:", ex)
            self.erro_text.value = "E-mail ou senha incorretos."
            self.btn_login.content = "Entrar"
            self.btn_login.disabled = False
            self.main_page.update()

# --- LAYOUT PRINCIPAL ---
class MainContent(ft.Container):
    def __init__(self, app_page: ft.Page):
        super().__init__()
        self.main_page = app_page
        self.main_page.mudar_aba_index = self.navegar_para
        self.expand = True
        self.bgcolor = BG_COLOR

        if os.path.exists(LOGO_PATH):
            drawer_brand = ft.Image(
                src=os.path.abspath(LOGO_PATH),
                width=140,
                border_radius=10,
                fit=ft.BoxFit.CONTAIN,
            )
        else:
            drawer_brand = ft.Text("Lu Art' Fest", size=22, weight=ft.FontWeight.BOLD, color=PRIMARY)

        drawer_header = ft.Container(
            content=ft.Column(
                [
                    drawer_brand,
                    ft.Text("Gestão de Eventos", size=12, color=TEXT_SECONDARY),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=4,
            ),
            bgcolor=BG_COLOR,
            padding=ft.Padding.symmetric(horizontal=16, vertical=20),
            alignment=ft.Alignment.CENTER,
        )

        self.drawer_control = ft.NavigationDrawer(
            bgcolor=CARD_BG,
            indicator_color=ACCENT_LIGHT,
            on_change=self.mudar_aba,
            controls=[
                drawer_header,
                ft.Divider(height=1, color=CARD_BORDER),
                ft.NavigationDrawerDestination(icon=ft.Icons.DASHBOARD, label="Início"),
                ft.Divider(color=CARD_BORDER),
                ft.NavigationDrawerDestination(icon=ft.Icons.CALENDAR_MONTH, label="Agenda"),
                ft.NavigationDrawerDestination(icon=ft.Icons.PARTY_MODE, label="Eventos"),
                ft.NavigationDrawerDestination(icon=ft.Icons.PEOPLE, label="Clientes"),
                ft.NavigationDrawerDestination(icon=ft.Icons.INVENTORY_2, label="Inventário"),
                ft.NavigationDrawerDestination(icon=ft.Icons.CARD_GIFTCARD, label="Pegue e Monte"),
                ft.Divider(color=CARD_BORDER),
                ft.NavigationDrawerDestination(icon=ft.Icons.MUSIC_NOTE, label="Músicas"),
                ft.NavigationDrawerDestination(icon=ft.Icons.DESCRIPTION, label="Contratos"),
                ft.NavigationDrawerDestination(icon=ft.Icons.ATTACH_MONEY, label="Financeiro"),
                ft.Divider(color=CARD_BORDER),
                ft.Container(
                    content=ft.Button(
                        content="Sair",
                        icon=ft.Icons.LOGOUT,
                        bgcolor=ft.Colors.RED_50,
                        color=ft.Colors.RED_700,
                        on_click=self.fazer_logout,
                    ),
                    padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                ),
                ft.Container(
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.INFO_OUTLINE, size=14, color=TEXT_SECONDARY),
                            ft.Text(
                                f"Versão v{APP_VERSION} • Verificar atualizações",
                                size=11,
                                color=TEXT_SECONDARY,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=6,
                    ),
                    padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                    ink=True,
                    on_click=self.verificar_atualizacao_manual,
                ),
            ],
        )

        self.bottom_nav = ft.NavigationBar(
            bgcolor=CARD_BG,
            indicator_color=ACCENT_LIGHT,
            on_change=self.mudar_atalho,
            destinations=[
                ft.NavigationBarDestination(
                    icon=ft.Icon(ft.Icons.HOME, color=SECONDARY),
                    selected_icon=ft.Icon(ft.Icons.HOME, color=PRIMARY),
                    label="Início",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icon(ft.Icons.CALENDAR_MONTH, color=SECONDARY),
                    selected_icon=ft.Icon(ft.Icons.CALENDAR_MONTH, color=PRIMARY),
                    label="Agenda",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icon(ft.Icons.PARTY_MODE, color=SECONDARY),
                    selected_icon=ft.Icon(ft.Icons.PARTY_MODE, color=PRIMARY),
                    label="Eventos",
                ),
                ft.NavigationBarDestination(
                    icon=ft.Icon(ft.Icons.PEOPLE, color=SECONDARY),
                    selected_icon=ft.Icon(ft.Icons.PEOPLE, color=PRIMARY),
                    label="Clientes",
                ),
            ],
        )

        self.area_conteudo = ft.Container(expand=True, padding=20, bgcolor=BG_COLOR)
        self.sincronizando_agora = False
        self.sync_action_container = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=6),
            border_radius=20,
            on_click=self.sincronizar_manual,
        )
        self.atualizar_status_sync(atualizar_pagina=False)
        
        # AppBar e conteúdo no Column; a NavigationBar fica na propriedade navigation_bar da ft.View
        self.content = ft.Column(
            [
                ft.AppBar(
                    title=ft.Text("Lu Art' Fest", color=ft.Colors.WHITE, weight=ft.FontWeight.BOLD),
                    bgcolor=PRIMARY,
                    color=ft.Colors.WHITE,
                    leading=ft.IconButton(icon=ft.Icons.MENU, icon_color=ft.Colors.WHITE, on_click=self.abrir_menu_lateral),
                    actions=[
                        self.sync_action_container
                    ]
                ),
                self.area_conteudo,
            ],
            spacing=0,
            expand=True
        )

    def atualizar_status_sync(self, atualizar_pagina: bool = True):
        if self.sincronizando_agora:
            self.sync_action_container.content = ft.Row(
                [
                    ft.ProgressRing(width=18, height=18, stroke_width=2, color=ft.Colors.WHITE),
                ],
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
            self.sync_action_container.tooltip = "Sincronizando..."
            self.sync_action_container.on_click = None
        else:
            pendentes = self.main_page.db.contar_pendentes_sync()
            if pendentes == 0:
                self.sync_action_container.content = ft.Icon(
                    ft.Icons.CLOUD_DONE,
                    color=ft.Colors.GREEN_200,
                    size=24,
                )
                self.sync_action_container.tooltip = "Tudo sincronizado"
            else:
                label_alteracoes = "alteração pendente" if pendentes == 1 else "alterações pendentes"
                self.sync_action_container.content = ft.Row(
                    [
                        ft.Icon(ft.Icons.CLOUD_UPLOAD, color=ft.Colors.ORANGE_200, size=22),
                        ft.Container(
                            content=ft.Text(
                                str(pendentes),
                                size=11,
                                weight=ft.FontWeight.BOLD,
                                color=PRIMARY,
                            ),
                            bgcolor=ACCENT_LIGHT,
                            border_radius=10,
                            padding=ft.Padding.symmetric(horizontal=6, vertical=1),
                        ),
                    ],
                    tight=True,
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                )
                self.sync_action_container.tooltip = f"{pendentes} {label_alteracoes} — clique para sincronizar"
            self.sync_action_container.on_click = self.sincronizar_manual

        if atualizar_pagina:
            self.main_page.update()

    def sincronizar_manual(self, e):
        if self.sincronizando_agora:
            return
        client_auth = getattr(self.main_page, "supabase_client", None) or supabase
        sync_engine = SupabaseSync(self.main_page.db, supabase_client=client_auth)

        if not sync_engine.esta_autenticado():
            self.main_page.show_dialog(
                ft.SnackBar(
                    content=ft.Text("Faça login para sincronizar com a nuvem.", color=ft.Colors.WHITE),
                    bgcolor=ft.Colors.ORANGE_800,
                )
            )
            self.main_page.update()
            return

        self.sincronizando_agora = True
        self.atualizar_status_sync()

        threading.Thread(target=self._executar_sync_bg, args=(sync_engine,), daemon=True).start()

    def _executar_sync_bg(self, sync_engine):
        sucesso = False
        erro_msg = ""
        eh_erro_rede = False
        try:
            sucesso = bool(sync_engine.iniciar_sincronizacao())
            erro_msg = sync_engine.ultimo_erro_resumido()
            eh_erro_rede = bool(sync_engine.eh_erro_rede)
        except Exception as ex:
            print(f"[SYNC ERRO] Falha inesperada na sincronização: {ex}")
            sucesso = False
            erro_msg = f"{ex.__class__.__name__}: {ex}"
            eh_erro_rede = SupabaseSync._classificar_erro_rede(ex)
        asyncio.run_coroutine_threadsafe(
            self._finalizar_sync(sucesso, erro_msg, eh_erro_rede),
            self.main_page.loop,
        )

    async def _finalizar_sync(self, sucesso: bool, erro_msg: str = "", eh_erro_rede: bool = False):
        self.sincronizando_agora = False
        self.atualizar_status_sync(atualizar_pagina=False)

        if hasattr(self, 'current_index'):
            self.navegar_para(self.current_index)

        if sucesso:
            msg = "Sincronização concluída"
            cor_bg = ft.Colors.GREEN_700
        elif eh_erro_rede:
            msg = "Sem conexão — dados salvos offline"
            cor_bg = ft.Colors.ORANGE_800
        else:
            detalhe = erro_msg or "Falha inesperada na sincronização"
            msg = f"Erro ao sincronizar: {detalhe}"
            cor_bg = ft.Colors.RED_700

        self.main_page.show_dialog(
            ft.SnackBar(
                content=ft.Text(msg, color=ft.Colors.WHITE),
                bgcolor=cor_bg,
            )
        )
        self.main_page.update()

    async def abrir_menu_lateral(self, e):
        views = getattr(self.main_page, "views", None)
        if views and hasattr(views[-1], "show_drawer"):
            await views[-1].show_drawer()
        else:
            await self.main_page.show_drawer()

    async def fechar_menu_lateral(self):
        fechou = False
        views = getattr(self.main_page, "views", None)
        if views and getattr(views[-1], "drawer", None) is not None and hasattr(views[-1], "close_drawer"):
            try:
                await views[-1].close_drawer()
                fechou = True
            except Exception:
                pass
        elif getattr(self.main_page, "drawer", None) is not None and hasattr(self.main_page, "close_drawer"):
            try:
                await self.main_page.close_drawer()
                fechou = True
            except Exception:
                pass

        if not fechou and hasattr(self.main_page, "close_drawer"):
            try:
                await self.main_page.close_drawer()
                fechou = True
            except Exception:
                pass

        try:
            self.drawer_control.open = False
        except Exception:
            pass
        self.main_page.update()

    async def fazer_logout(self, e):
        await self.fechar_menu_lateral()

        client_auth = getattr(self.main_page, "supabase_client", None) or supabase
        if client_auth:
            try:
                client_auth.auth.sign_out()
            except Exception as ex:
                print(f"[LOGOUT AVISO] Erro ao encerrar sessão no Supabase: {ex}")

        try:
            self.main_page.db.limpar_sessao()
        except Exception as ex:
            print(f"[LOGOUT AVISO] Erro ao limpar sessão local: {ex}")

        self.main_page.supabase_client = None
        self._definir_fab(None)
        self.main_page.navigate("/")

    def _definir_fab(self, fab):
        self.main_page.floating_action_button = None
        views = getattr(self.main_page, "views", None)
        if views:
            views[-1].floating_action_button = fab

    async def mudar_aba(self, e):
        index = e.control.selected_index
        await self.fechar_menu_lateral()
        if index is not None:
            self.navegar_para(index)

    async def verificar_atualizacao_manual(self, e):
        await self.fechar_menu_lateral()
        await verificar_atualizacao(self.main_page, manual=True)

    def mudar_atalho(self, e):
        mapa = {0: 0, 1: 1, 2: 2, 3: 3}
        self.navegar_para(mapa.get(e.control.selected_index, 0))

    def navegar_para(self, index):
        self.current_index = index
        self._definir_fab(None)

        try:
            if index == 0: 
                view = HomeView(self.main_page, self.main_page.db, self.mudar_conteudo)
                self.area_conteudo.content = view
            elif index == 1: 
                view = AgendaView(self.main_page, self.main_page.db, self.mudar_conteudo)
                self.area_conteudo.content = view
            elif index == 2: 
                view = EventosView(self.main_page, self.main_page.db, self.mudar_conteudo)
                self.area_conteudo.content = view
                self._definir_fab(view.btn_adicionar)
            elif index == 3: 
                view = ClientesView(self.main_page, self.main_page.db)
                self.area_conteudo.content = view
                self._definir_fab(view.btn_adicionar)
            elif index == 4: 
                view = InventarioView(self.main_page, self.main_page.db)
                self.area_conteudo.content = view
                self._definir_fab(view.btn_adicionar)
            elif index == 5:
                view = PegueEMonteView(self.main_page, self.main_page.db)
                self.area_conteudo.content = view
                self._definir_fab(view.btn_adicionar)
            elif index == 6: 
                view = MusicasView(self.main_page, self.main_page.db, self.mudar_conteudo)
                self.area_conteudo.content = view
            elif index == 7:
                view = ContratosView(self.main_page, self.main_page.db)
                self.area_conteudo.content = view
                self._definir_fab(None)
            elif index == 8: 
                view = FinanceiroView(self.main_page, self.main_page.db)
                self.area_conteudo.content = view
            else:
                self.area_conteudo.content = ft.Text("Em breve")
        except Exception as ex:
            print(f"Erro ao carregar a tela {index}: {ex}")
            self.area_conteudo.content = ft.Text(f"Erro ao carregar a tela: {ex}", color=ft.Colors.RED)

        self.atualizar_status_sync(atualizar_pagina=False)
        self.main_page.update()

    def mudar_conteudo(self, novo_conteudo):
        self.area_conteudo.content = novo_conteudo
        self.main_page.update()


def _eh_erro_token_invalido(exc: Exception) -> bool:
    """Identifica erro explícito de token/sessão inválida ou revogada no Supabase Auth."""
    msg = str(exc).lower()
    indicadores = (
        "invalid refresh token",
        "refresh token not found",
        "refresh_token_not_found",
        "invalid jwt",
        "bad_jwt",
        "jwt expired",
        "token has expired",
        "session_not_found",
        "session not found",
        "invalid_grant",
        "revoked",
        "user not found",
    )
    return any(ind in msg for ind in indicadores)


# --- CONTROLE DE ROTAS ---
def main(page: ft.Page):
    page.title = "Lu Art' Fest"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed=PRIMARY)
    page.bgcolor = BG_COLOR
    page.padding = 0
    page.window_width = 400
    page.window_height = 800

    page.db = DatabaseManager()
    iniciar_no_home = False

    if PULAR_LOGIN:
        iniciar_no_home = True
        sync_engine = SupabaseSync(page.db, supabase_client=supabase)
        threading.Thread(target=sync_engine.iniciar_sincronizacao, daemon=True).start()
    else:
        sessao = page.db.obter_sessao()
        if sessao and sessao.get("access_token") and sessao.get("refresh_token"):
            if supabase:
                try:
                    res = supabase.auth.set_session(
                        sessao["access_token"],
                        sessao["refresh_token"],
                    )
                    nova_sessao = getattr(res, "session", None)
                    if nova_sessao and getattr(nova_sessao, "access_token", None):
                        page.db.salvar_sessao(
                            sessao.get("email", ""),
                            nova_sessao.access_token,
                            nova_sessao.refresh_token or sessao["refresh_token"],
                        )
                    page.supabase_client = supabase
                    sync_engine = SupabaseSync(page.db, supabase_client=supabase)
                    threading.Thread(target=sync_engine.iniciar_sincronizacao, daemon=True).start()
                    iniciar_no_home = True
                except Exception as ex:
                    print(f"[LOGIN PERSISTENTE AVISO] Falha ao restaurar sessão no Supabase: {ex}")
                    if SupabaseSync._classificar_erro_rede(ex):
                        # Offline-first: sem internet, mantém logado no /home
                        page.supabase_client = supabase
                        iniciar_no_home = True
                    elif _eh_erro_token_invalido(ex):
                        # Token explicitamente inválido/revogado: limpa e exige novo login
                        page.db.limpar_sessao()
                        iniciar_no_home = False
                    else:
                        # Outros erros temporários: preserva modo offline-first
                        page.supabase_client = supabase
                        iniciar_no_home = True
            else:
                iniciar_no_home = True

    estado_inicial = {"redirecionar_home": iniciar_no_home}

    def route_change(route_obj=None):
        page.views.clear()

        abrir_home = page.route == "/home" or PULAR_LOGIN
        if estado_inicial["redirecionar_home"]:
            estado_inicial["redirecionar_home"] = False
            abrir_home = True

        if abrir_home:
            main_content = MainContent(page)
            page.views.append(
                ft.View(
                    route="/home",
                    controls=[main_content],
                    drawer=main_content.drawer_control,
                    navigation_bar=main_content.bottom_nav,
                    bgcolor=BG_COLOR,
                    padding=0,
                )
            )
            main_content.navegar_para(0)
            if not getattr(page, "_update_checked", False):
                page._update_checked = True
                page.run_task(verificar_atualizacao, page)
        else:
            page.views.append(
                ft.View(
                    route="/",
                    controls=[LoginContent(page)],
                    bgcolor=BG_COLOR,
                    padding=0,
                )
            )
        page.update()

    page.on_route_change = route_change
    route_change()

if __name__ == "__main__":
    ft.run(main)