import flet as ft
import logging
import mimetypes
import os
import re
import traceback
import urllib.parse
import urllib.request
import webbrowser
from src.database.sqlite_manager import DatabaseManager
from src.utils.cloudinary_uploader import resumir_erro_upload, upload_foto
from src.utils.theme import ACCENT_LIGHT, BG_COLOR, CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY

logger = logging.getLogger(__name__)


class PegueEMonteView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.expand = True

        if not hasattr(self.main_page, "_file_picker"):
            self.main_page._file_picker = ft.FilePicker()
            if hasattr(self.main_page, "services"):
                self.main_page.services.append(self.main_page._file_picker)
        self.file_picker = self.main_page._file_picker
        self.url_launcher = ft.UrlLauncher()

        self.caminho_foto_temp = ""
        self.lista_kits = ft.ListView(expand=True, spacing=10, padding=10)

        self.campo_busca = ft.TextField(
            label="Buscar kit por nome",
            prefix_icon=ft.Icons.SEARCH,
            on_change=self.filtrar_kits,
            border_radius=10,
            expand=True,
        )

        self.btn_adicionar = ft.FloatingActionButton(
            icon=ft.Icons.ADD,
            bgcolor=PRIMARY,
            foreground_color=ft.Colors.WHITE,
            on_click=self.abrir_formulario,
        )

        self.content = ft.Column(
            [
                ft.Text("Pegue e Monte (Kits)", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Row([self.campo_busca]),
                ft.Divider(),
                self.lista_kits,
            ],
            expand=True,
        )

        self.carregar_kits()

    @staticmethod
    def _formatar_moeda(valor) -> str:
        num = float(valor or 0.0)
        return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def filtrar_kits(self, e):
        self.carregar_kits(self.campo_busca.value or "")

    def carregar_kits(self, filtro: str = ""):
        self.lista_kits.controls.clear()
        todos = self.db.obter_inventario()
        kits = [i for i in todos if bool(i.get("is_kit"))]
        termo = filtro.strip().lower()

        for kit in kits:
            if termo and termo not in (kit.get("nome_item") or "").lower():
                continue

            status_txt = kit.get("status_conservacao") or "Normal"
            cor_status = ft.Colors.GREEN_700 if status_txt == "Normal" else ft.Colors.RED_700
            bg_status = ft.Colors.GREEN_50 if status_txt == "Normal" else ft.Colors.RED_50
            valor_fmt = self._formatar_moeda(kit.get("valor_aluguel"))

            foto_widget = ft.Container(
                content=ft.Icon(ft.Icons.CARD_GIFTCARD, color=PRIMARY, size=28),
                width=56,
                height=56,
                bgcolor=BG_COLOR,
                border_radius=8,
                border=ft.Border.all(1, CARD_BORDER),
                alignment=ft.Alignment.CENTER,
            )
            foto_url = kit.get("foto_url") or ""
            if foto_url:
                if foto_url.startswith("http"):
                    foto_widget = ft.Image(src=foto_url, width=56, height=56, border_radius=8, fit=ft.BoxFit.COVER)
                elif os.path.exists(foto_url):
                    foto_widget = ft.Image(src=os.path.abspath(foto_url), width=56, height=56, border_radius=8, fit=ft.BoxFit.COVER)

            composicao = self.db.obter_composicao_kit(kit["id"])
            if composicao:
                resumo_pecas = ", ".join(f"{c['quantidade']}x {c['nome_item']}" for c in composicao)
            else:
                resumo_pecas = "Sem peças vinculadas"

            badge_status = ft.Container(
                content=ft.Text(status_txt, size=10, color=cor_status, weight=ft.FontWeight.BOLD),
                bgcolor=bg_status,
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
            )

            col_centro = ft.Column(
                [
                    ft.Row(
                        [
                            ft.Text(
                                kit["nome_item"],
                                size=15,
                                weight=ft.FontWeight.BOLD,
                                color=TEXT_PRIMARY,
                                expand=True,
                            ),
                            ft.Container(
                                content=ft.Text("KIT", size=9, color=PRIMARY, weight=ft.FontWeight.BOLD),
                                bgcolor=ACCENT_LIGHT,
                                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                                border_radius=4,
                            ),
                        ],
                        spacing=6,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Text(
                        f"{kit.get('categoria') or 'Pegue e Monte'} • Qtd: {kit.get('quantidade_total', 1)} un.",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Text(
                        f"Peças: {resumo_pecas}",
                        size=11,
                        color=TEXT_SECONDARY,
                        italic=True,
                    ),
                    ft.Row(
                        [
                            ft.Text(valor_fmt, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700),
                            badge_status,
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        wrap=True,
                    ),
                ],
                expand=True,
                spacing=4,
            )

            col_acoes = ft.Column(
                [
                    ft.IconButton(
                        icon=ft.Icons.SHARE,
                        icon_color=ft.Colors.GREEN_600,
                        icon_size=20,
                        tooltip="Compartilhar no WhatsApp",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, k=kit: self.main_page.run_task(self.compartilhar_kit, k),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.EDIT,
                        icon_color=ft.Colors.BLUE_600,
                        icon_size=20,
                        tooltip="Editar Kit",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, k=kit: self.abrir_formulario(e, k),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DELETE,
                        icon_color=ft.Colors.RED_400,
                        icon_size=20,
                        tooltip="Excluir Kit",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, k=kit: self.excluir_kit(k),
                    ),
                ],
                spacing=0,
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )

            card = ft.Container(
                content=ft.Row(
                    [foto_widget, col_centro, col_acoes],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=12,
                ),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                bgcolor=CARD_BG,
                border_radius=10,
                border=ft.Border.all(1, CARD_BORDER),
            )
            self.lista_kits.controls.append(card)

        if not self.lista_kits.controls:
            msg = "Nenhum kit encontrado para essa busca." if termo else "Nenhum kit Pegue e Monte cadastrado."
            self.lista_kits.controls.append(ft.Text(msg, color=ft.Colors.GREY_500, italic=True))

        self.main_page.update()

    def _obter_share_service(self) -> ft.Share:
        share_existente = getattr(self.main_page, "_share_service", None)
        if isinstance(share_existente, ft.Share):
            return share_existente
        services = getattr(self.main_page, "services", None)
        if services is not None:
            for svc in services:
                if isinstance(svc, ft.Share):
                    self.main_page._share_service = svc
                    return svc
            share = ft.Share()
            services.append(share)
            self.main_page._share_service = share
            try:
                self.main_page.update()
            except Exception:
                pass
            return share
        share = ft.Share()
        self.main_page._share_service = share
        return share

    def montar_mensagem_kit(self, kit: dict, incluir_url_foto: bool = False) -> str:
        valor_fmt = self._formatar_moeda(kit.get("valor_aluguel"))
        linhas = [
            f"*{kit['nome_item']}*",
            f"Valor do aluguel: {valor_fmt}",
        ]
        composicao = self.db.obter_composicao_kit(kit["id"])
        if composicao:
            linhas.append("")
            linhas.append("Peças inclusas no Kit:")
            for comp in composicao:
                linhas.append(f"- {comp['quantidade']}x {comp['nome_item']}")

        foto_url = (kit.get("foto_url") or "").strip()
        if incluir_url_foto and foto_url.startswith("http"):
            linhas.append("")
            linhas.append(f"Foto: {foto_url}")

        return "\n".join(linhas)

    @staticmethod
    def _carregar_bytes_foto(foto_url: str):
        url = (foto_url or "").strip()
        if not url:
            return None
        if url.startswith("http://") or url.startswith("https://"):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "LuArtFestApp/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    dados = resp.read()
                    content_type = resp.headers.get_content_type() or ""
                url_sem_query = url.split("?")[0]
                nome = os.path.basename(url_sem_query) or "kit.jpg"
                if "." not in nome:
                    nome += ".jpg"
                mime = content_type if content_type.startswith("image/") else (mimetypes.guess_type(nome)[0] or "image/jpeg")
                return dados, mime, nome
            except Exception as ex:
                print(f"[PEGUE E MONTE SHARE AVISO] Falha ao baixar foto '{url}': {ex}")
                return None
        if os.path.exists(url):
            try:
                with open(url, "rb") as f:
                    dados = f.read()
                nome = os.path.basename(url) or "kit.jpg"
                mime = mimetypes.guess_type(nome)[0] or "image/jpeg"
                return dados, mime, nome
            except Exception as ex:
                print(f"[PEGUE E MONTE SHARE AVISO] Falha ao ler foto local '{url}': {ex}")
                return None
        return None

    async def _abrir_whatsapp_texto(self, mensagem: str):
        wa_url = f"https://wa.me/?text={urllib.parse.quote(mensagem)}"
        try:
            if hasattr(self.main_page, "launch_url"):
                await self.main_page.launch_url(wa_url)
            else:
                await self.url_launcher.launch_url(wa_url)
        except Exception:
            webbrowser.open(wa_url)

    async def compartilhar_kit(self, kit: dict):
        eh_android = getattr(self.main_page, "platform", None) == ft.PagePlatform.ANDROID
        foto_url = (kit.get("foto_url") or "").strip()

        if eh_android and foto_url:
            dados_foto = self._carregar_bytes_foto(foto_url)
            if dados_foto:
                img_bytes, mime_type, nome_arquivo = dados_foto
                mensagem = self.montar_mensagem_kit(kit, incluir_url_foto=False)
                try:
                    share = self._obter_share_service()
                    arquivo = ft.ShareFile.from_bytes(img_bytes, mime_type=mime_type, name=nome_arquivo)
                    await share.share_files([arquivo], title=kit["nome_item"], text=mensagem)
                    return
                except Exception as ex:
                    print(f"[PEGUE E MONTE SHARE AVISO] Falha ao compartilhar via ft.Share: {ex}")

        mensagem_wa = self.montar_mensagem_kit(kit, incluir_url_foto=True)
        await self._abrir_whatsapp_texto(mensagem_wa)

    def formatar_valor(self, e):
        nums = re.sub(r"\D", "", e.control.value or "")
        if not nums:
            e.control.value = "R$ 0,00"
        else:
            e.control.value = self._formatar_moeda(int(nums) / 100)
        e.control.update()

    async def escolher_foto(self, e):
        files = await self.file_picker.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE)
        if files:
            self.caminho_foto_temp = files[0].path
            self.preview_foto.src = os.path.abspath(self.caminho_foto_temp)
            self.preview_foto.visible = True
            self.main_page.update()

    def abrir_formulario(self, e, kit=None):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        self.caminho_foto_temp = kit.get("foto_url", "") if kit else ""
        composicao_atual = self.db.obter_composicao_kit(kit["id"]) if kit else []
        itens_soltos = self.db.obter_moveis_para_kit()

        quantidades = {m["id"]: 0 for m in itens_soltos}
        for comp in composicao_atual:
            if comp["item_id"] in quantidades:
                quantidades[comp["item_id"]] = int(comp["quantidade"])

        nome = ft.TextField(
            label="Nome do Kit",
            value=kit["nome_item"] if kit else "",
            hint_text="Ex: Kit Pegue e Monte Minimalista Dourado",
        )
        categoria = ft.TextField(
            label="Categoria",
            value=kit.get("categoria", "Pegue e Monte") if kit else "Pegue e Monte",
        )
        qtd = ft.TextField(
            label="Quantidade em Estoque",
            value=str(kit["quantidade_total"]) if kit else "1",
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        valor_field = ft.TextField(
            label="Valor do Aluguel",
            value=self._formatar_moeda(kit.get("valor_aluguel", 0.0) if kit else 0.0),
            on_change=self.formatar_valor,
            keyboard_type=ft.KeyboardType.NUMBER,
            expand=True,
        )
        status_dd = ft.Dropdown(
            label="Status",
            options=[
                ft.dropdown.Option(key="Normal", text="Normal"),
                ft.dropdown.Option(key="Manutenção", text="Em Manutenção"),
            ],
            value=kit["status_conservacao"] if kit else "Normal",
        )

        preview_src = ""
        if self.caminho_foto_temp:
            preview_src = (
                self.caminho_foto_temp
                if self.caminho_foto_temp.startswith("http")
                else os.path.abspath(self.caminho_foto_temp)
            )
        self.preview_foto = ft.Image(
            src=preview_src,
            width=100,
            height=100,
            fit=ft.BoxFit.COVER,
            border_radius=10,
            visible=bool(preview_src),
        )
        btn_foto = ft.Button(
            content="Selecionar Foto",
            icon=ft.Icons.CAMERA_ALT,
            on_click=self.escolher_foto,
            bgcolor=ft.Colors.BLUE_50,
            color=ft.Colors.BLUE_900,
        )

        def calcular_valor_pecas(ev):
            total = sum(
                float(m.get("valor_aluguel") or 0.0) * quantidades[m["id"]]
                for m in itens_soltos
                if quantidades[m["id"]] > 0
            )
            valor_field.value = self._formatar_moeda(total)
            self.main_page.update()

        btn_calc = ft.IconButton(
            icon=ft.Icons.CALCULATE,
            tooltip="Calcular valor somando as peças selecionadas",
            on_click=calcular_valor_pecas,
        )

        # --- SELETOR DE PEÇAS DO INVENTÁRIO (is_kit = 0) ---
        textos_qtd = {}

        def alterar_qtd(item_id, delta):
            quantidades[item_id] = max(0, quantidades[item_id] + delta)
            textos_qtd[item_id].value = str(quantidades[item_id])
            self.main_page.update()

        linhas_pecas = []
        if not itens_soltos:
            linhas_pecas.append(
                ft.Text(
                    "Nenhum item solto cadastrado no Inventário ainda.",
                    size=12,
                    italic=True,
                    color=ft.Colors.GREY_600,
                )
            )
        else:
            for movel in itens_soltos:
                txt_q = ft.Text(
                    str(quantidades[movel["id"]]),
                    size=14,
                    width=28,
                    text_align=ft.TextAlign.CENTER,
                    weight=ft.FontWeight.BOLD,
                )
                textos_qtd[movel["id"]] = txt_q
                linhas_pecas.append(
                    ft.Container(
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(movel["nome_item"], weight=ft.FontWeight.BOLD, size=13),
                                        ft.Text(
                                            f"{self._formatar_moeda(movel.get('valor_aluguel'))} | Estoque: {movel['quantidade_total']}",
                                            size=11,
                                            color=ft.Colors.GREY_600,
                                        ),
                                    ],
                                    spacing=1,
                                    expand=True,
                                ),
                                ft.Row(
                                    [
                                        ft.IconButton(
                                            icon=ft.Icons.REMOVE_CIRCLE_OUTLINE,
                                            icon_color=ft.Colors.RED_400,
                                            on_click=lambda ev, i=movel["id"]: alterar_qtd(i, -1),
                                        ),
                                        txt_q,
                                        ft.IconButton(
                                            icon=ft.Icons.ADD_CIRCLE_OUTLINE,
                                            icon_color=ft.Colors.GREEN_600,
                                            on_click=lambda ev, i=movel["id"]: alterar_qtd(i, 1),
                                        ),
                                    ],
                                    spacing=0,
                                ),
                            ]
                        ),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                        bgcolor=ft.Colors.GREY_50,
                        border_radius=8,
                        border=ft.Border.all(1, ft.Colors.GREY_300),
                    )
                )

        def salvar(ev):
            if not (nome.value or "").strip():
                nome.error_text = "O nome do kit é obrigatório"
                self.main_page.update()
                return

            caminho_final_foto = self.caminho_foto_temp
            erro_upload_msg = None

            if (
                self.caminho_foto_temp
                and not self.caminho_foto_temp.startswith("http")
                and os.path.exists(self.caminho_foto_temp)
            ):
                btn_salvar.content = "Enviando Foto..."
                btn_salvar.disabled = True
                self.main_page.update()

                try:
                    url_cloudinary = upload_foto(self.caminho_foto_temp)
                    if url_cloudinary:
                        caminho_final_foto = url_cloudinary
                except Exception as ex:
                    print(f"[PEGUE E MONTE ERRO] Falha no upload da foto '{self.caminho_foto_temp}': {ex}")
                    traceback.print_exc()
                    logger.exception("Falha ao enviar foto do kit '%s'", nome.value)
                    erro_upload_msg = resumir_erro_upload(ex)
                    caminho_final_foto = self.caminho_foto_temp
                finally:
                    btn_salvar.content = "Salvar"
                    btn_salvar.disabled = False

            valor_limpo = (valor_field.value or "R$ 0,00").replace("R$ ", "").replace(".", "").replace(",", ".").strip()
            try:
                valor_float = float(valor_limpo)
            except ValueError:
                valor_float = 0.0

            try:
                qtd_int = int(qtd.value)
            except (ValueError, TypeError):
                qtd_int = 1

            dados = {
                "id": kit["id"] if kit else None,
                "nome_item": nome.value.strip(),
                "categoria": (categoria.value or "Pegue e Monte").strip(),
                "quantidade_total": qtd_int,
                "status_conservacao": status_dd.value or "Normal",
                "is_kit": 1,
                "valor_aluguel": valor_float,
                "foto_url": caminho_final_foto,
            }

            novo_id = self.db.salvar_inventario(dados)

            composicao_nova = [
                {"item_id": m["id"], "quantidade": quantidades[m["id"]]}
                for m in itens_soltos
                if quantidades[m["id"]] > 0
            ]
            self.db.salvar_composicao_kit(novo_id, composicao_nova)

            self.main_page.pop_dialog()
            self.carregar_kits(self.campo_busca.value or "")

            if erro_upload_msg:
                self.main_page.show_dialog(
                    ft.AlertDialog(
                        title=ft.Text("Salvo localmente (foto pendente)"),
                        content=ft.Text(
                            "O kit foi salvo no dispositivo com a foto local para sincronizar depois.\n\n"
                            f"Motivo do erro no envio:\n{erro_upload_msg}"
                        ),
                        actions=[ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())],
                    )
                )

            self.main_page.update()

        btn_salvar = ft.Button(
            content="Salvar",
            on_click=salvar,
            bgcolor=PRIMARY,
            color=ft.Colors.WHITE,
        )

        dialog = ft.AlertDialog(
            title=ft.Text("Editar Kit Pegue e Monte" if kit else "Novo Kit Pegue e Monte"),
            content=ft.Container(
                content=ft.Column(
                    [
                        ft.Row([self.preview_foto], alignment=ft.MainAxisAlignment.CENTER),
                        btn_foto,
                        nome,
                        categoria,
                        qtd,
                        ft.Row([valor_field, btn_calc]),
                        status_dd,
                        ft.Divider(),
                        ft.Text("Peças do Inventário no Kit", size=14, weight=ft.FontWeight.BOLD, color=PRIMARY),
                        *linhas_pecas,
                    ],
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                ),
                width=420,
                height=460,
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                btn_salvar,
            ],
        )
        self.main_page.show_dialog(dialog)

    def excluir_kit(self, kit: dict):
        try:
            self.main_page.pop_dialog()
        except Exception:
            pass

        def deletar(e):
            if kit.get("foto_url") and not kit["foto_url"].startswith("http") and os.path.exists(kit["foto_url"]):
                try:
                    os.remove(kit["foto_url"])
                except Exception:
                    pass

            self.db.deletar_inventario(kit["id"])
            self.main_page.pop_dialog()
            self.carregar_kits(self.campo_busca.value or "")

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Kit"),
            content=ft.Text(f"Tem certeza que deseja excluir o kit '{kit['nome_item']}'?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda _: self.main_page.pop_dialog()),
                ft.Button(
                    content="Excluir",
                    on_click=deletar,
                    bgcolor=ft.Colors.RED_600,
                    color=ft.Colors.WHITE,
                ),
            ],
        )
        self.main_page.show_dialog(dialog)
