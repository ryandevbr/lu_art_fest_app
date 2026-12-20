import flet as ft
from datetime import datetime
from src.database.sqlite_manager import DatabaseManager
from src.utils.pdf_opener import abrir_ou_salvar_pdf
from src.utils.theme import ACCENT_LIGHT, CARD_BG, CARD_BORDER, PRIMARY, SECONDARY, TEXT_PRIMARY, TEXT_SECONDARY


class ContratosView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.expand = True

        self.lista_contratos = ft.ListView(expand=True, spacing=10, padding=10)

        self.campo_busca = ft.TextField(
            label="Buscar por nome do cliente",
            prefix_icon=ft.Icons.SEARCH,
            on_change=self.filtrar_contratos,
            border_radius=10,
            expand=True,
        )

        self.content = ft.Column(
            [
                ft.Text("Histórico de Contratos", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Row([self.campo_busca]),
                ft.Divider(),
                self.lista_contratos,
            ],
            expand=True,
        )

        self.carregar_contratos()

    @staticmethod
    def _formatar_data(valor: str, incluir_hora: bool = False) -> str:
        if not valor:
            return "Não informada"
        try:
            dt = datetime.fromisoformat(valor)
            return dt.strftime("%d/%m/%Y %H:%M") if incluir_hora else dt.strftime("%d/%m/%Y")
        except Exception:
            if len(valor) >= 10 and valor[4] == "-" and valor[7] == "-":
                partes = valor[:10].split("-")
                return f"{partes[2]}/{partes[1]}/{partes[0]}"
            return valor

    @staticmethod
    def _formatar_moeda(valor) -> str:
        numero = float(valor or 0.0)
        return f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def filtrar_contratos(self, e):
        self.carregar_contratos(self.campo_busca.value or "")

    def carregar_contratos(self, filtro: str = ""):
        self.lista_contratos.controls.clear()
        contratos = self.db.obter_contratos()
        termo = filtro.strip().lower()

        for ct in contratos:
            cliente_nome = ct.get("cliente_nome") or "Cliente não informado"
            if termo and termo not in cliente_nome.lower():
                continue

            tipo_nome = ct.get("tipo_nome") or "Evento"
            data_evento_fmt = self._formatar_data(ct.get("data_evento"), incluir_hora=False)
            gerado_em_fmt = self._formatar_data(ct.get("gerado_em"), incluir_hora=True)
            valor_fmt = self._formatar_moeda(ct.get("valor_total"))
            arquivo_url = ct.get("arquivo_url") or ""
            eh_nuvem = arquivo_url.startswith("http")

            badge_origem = ft.Container(
                content=ft.Text(
                    "NUVEM" if eh_nuvem else "LOCAL",
                    size=10,
                    color=ft.Colors.WHITE,
                    weight=ft.FontWeight.BOLD,
                ),
                bgcolor=ft.Colors.BLUE_600 if eh_nuvem else SECONDARY,
                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                border_radius=4,
            )

            card = ft.Container(
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Icon(ft.Icons.DESCRIPTION, color=PRIMARY, size=28),
                                ft.Column(
                                    [
                                        ft.Row(
                                            [
                                                ft.Text(
                                                    cliente_nome,
                                                    weight=ft.FontWeight.BOLD,
                                                    size=16,
                                                    expand=True,
                                                ),
                                                badge_origem,
                                            ],
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        ),
                                        ft.Text(
                                            f"{tipo_nome} • Evento em {data_evento_fmt}",
                                            size=13,
                                            color=ft.Colors.GREY_800,
                                        ),
                                        ft.Text(
                                            f"Gerado em: {gerado_em_fmt} | Valor: {valor_fmt}",
                                            size=12,
                                            color=ft.Colors.GREY_600,
                                        ),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.START,
                        ),
                        ft.Row(
                            [
                                ft.Button(
                                    content="Abrir PDF",
                                    icon=ft.Icons.PICTURE_AS_PDF,
                                    bgcolor=ft.Colors.GREEN_700,
                                    color=ft.Colors.WHITE,
                                    on_click=lambda e, c=ct: self.main_page.run_task(self.abrir_pdf, c),
                                ),
                                ft.Button(
                                    content="Excluir",
                                    icon=ft.Icons.DELETE,
                                    bgcolor=ft.Colors.RED_50,
                                    color=ft.Colors.RED_700,
                                    on_click=lambda e, c=ct: self.confirmar_exclusao(c),
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.END,
                            spacing=8,
                        ),
                    ],
                    spacing=10,
                ),
                padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                bgcolor=CARD_BG,
                border_radius=10,
                border=ft.Border.all(1, CARD_BORDER),
            )
            self.lista_contratos.controls.append(card)

        if not self.lista_contratos.controls:
            msg = "Nenhum contrato encontrado para essa busca." if termo else "Nenhum contrato gerado ainda."
            self.lista_contratos.controls.append(
                ft.Text(msg, color=ft.Colors.GREY_500, italic=True)
            )

        self.main_page.update()

    async def abrir_pdf(self, contrato: dict):
        arquivo_url = (contrato.get("arquivo_url") or "").strip()
        if not arquivo_url:
            self.main_page.show_dialog(
                ft.AlertDialog(
                    title=ft.Text("Arquivo indisponível"),
                    content=ft.Text("Este contrato não possui caminho ou URL registrada."),
                    actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                )
            )
            return

        if arquivo_url.startswith("http"):
            await abrir_ou_salvar_pdf(self.main_page, caminho_local=None, url_publica=arquivo_url)
        else:
            await abrir_ou_salvar_pdf(self.main_page, caminho_local=arquivo_url, url_publica=None)

    def confirmar_exclusao(self, contrato: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        cliente_nome = contrato.get("cliente_nome") or "este cliente"

        def excluir(e):
            self.db.deletar_contrato(contrato["contrato_id"])
            self.main_page.pop_dialog()
            self.carregar_contratos(self.campo_busca.value or "")

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Contrato"),
            content=ft.Text(f"Deseja remover do histórico o contrato de {cliente_nome}?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button(
                    content="Excluir",
                    on_click=excluir,
                    bgcolor=ft.Colors.RED_600,
                    color=ft.Colors.WHITE,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)
