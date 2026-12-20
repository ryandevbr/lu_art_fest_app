import flet as ft
import logging
import mimetypes
import os
import re
import asyncio
import traceback
import urllib.parse
import urllib.request
import webbrowser
from src.database.sqlite_manager import DatabaseManager
from src.utils.cloudinary_uploader import resumir_erro_upload, upload_foto
from src.utils.theme import BG_COLOR, CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY

logger = logging.getLogger(__name__)

class InventarioView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.expand = True
        
        if not hasattr(self.main_page, "_file_picker"):
            self.main_page._file_picker = ft.FilePicker()
            self.main_page.services.append(self.main_page._file_picker)
        self.file_picker = self.main_page._file_picker
        self.url_launcher = ft.UrlLauncher()

        self.caminho_foto_temp = "" 
        self.composicao_kit_temp = [] 

        self.lista_inventario = ft.ListView(expand=True, spacing=10, padding=10)
        
        self.btn_adicionar = ft.FloatingActionButton(
            icon=ft.Icons.ADD, 
            bgcolor=PRIMARY,
            foreground_color=ft.Colors.WHITE,
            on_click=self.abrir_formulario
        )

        self.content = ft.Column(
            [
                ft.Text("Inventário de Decoração", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Divider(),
                self.lista_inventario
            ],
            expand=True
        )

        self.carregar_inventario()

    def carregar_inventario(self):
        self.lista_inventario.controls.clear()
        itens = [i for i in self.db.obter_inventario() if not i.get("is_kit")]
        
        for item in itens:
            status_txt = item.get("status_conservacao") or "Normal"
            cor_status = ft.Colors.GREEN_700 if status_txt == "Normal" else ft.Colors.RED_700
            bg_status = ft.Colors.GREEN_50 if status_txt == "Normal" else ft.Colors.RED_50
            valor_formatado = f"R$ {item.get('valor_aluguel', 0.0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

            foto_widget = ft.Container(
                content=ft.Icon(ft.Icons.INVENTORY_2, color=PRIMARY, size=28),
                width=56,
                height=56,
                bgcolor=BG_COLOR,
                border_radius=8,
                border=ft.Border.all(1, CARD_BORDER),
                alignment=ft.Alignment.CENTER,
            )
            foto_url = item.get("foto_url") or ""
            if foto_url:
                if foto_url.startswith("http"):
                    foto_widget = ft.Image(src=foto_url, width=56, height=56, border_radius=8, fit=ft.BoxFit.COVER)
                elif os.path.exists(foto_url):
                    foto_widget = ft.Image(src=os.path.abspath(foto_url), width=56, height=56, border_radius=8, fit=ft.BoxFit.COVER)

            badge_status = ft.Container(
                content=ft.Text(status_txt, size=10, color=cor_status, weight=ft.FontWeight.BOLD),
                bgcolor=bg_status,
                border_radius=6,
                padding=ft.Padding.symmetric(horizontal=6, vertical=2),
            )

            col_centro = ft.Column(
                [
                    ft.Text(
                        item["nome_item"],
                        size=15,
                        weight=ft.FontWeight.BOLD,
                        color=TEXT_PRIMARY,
                    ),
                    ft.Text(
                        f"{item.get('categoria') or 'Geral'} • Qtd: {item.get('quantidade_total', 1)} un.",
                        size=12,
                        color=TEXT_SECONDARY,
                    ),
                    ft.Row(
                        [
                            ft.Text(valor_formatado, size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700),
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
                        on_click=lambda e, i=item: self.main_page.run_task(self.compartilhar_item, i),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.EDIT,
                        icon_color=ft.Colors.BLUE_600,
                        icon_size=20,
                        tooltip="Editar Item",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, i=item: self.abrir_formulario(e, i),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.DELETE,
                        icon_color=ft.Colors.RED_400,
                        icon_size=20,
                        tooltip="Excluir Item",
                        style=ft.ButtonStyle(padding=4),
                        on_click=lambda e, i=item: self.excluir_item(i),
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
            self.lista_inventario.controls.append(card)
            
        if not self.lista_inventario.controls:
            self.lista_inventario.controls.append(ft.Text("Nenhum item cadastrado.", color=ft.Colors.GREY_500))
        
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

    def montar_mensagem_item(self, item: dict, incluir_url_foto: bool = False) -> str:
        valor_num = float(item.get("valor_aluguel") or 0.0)
        valor_fmt = f"R$ {valor_num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        linhas = [
            f"*{item['nome_item']}*",
            f"Valor do aluguel: {valor_fmt}",
        ]

        if item.get("is_kit"):
            composicao = self.db.obter_composicao_kit(item["id"])
            if composicao:
                linhas.append("")
                linhas.append("Itens inclusos no Kit:")
                for comp in composicao:
                    linhas.append(f"- {comp['quantidade']}x {comp['nome_item']}")

        foto_url = (item.get("foto_url") or "").strip()
        if incluir_url_foto and foto_url.startswith("http"):
            linhas.append("")
            linhas.append(f"Foto: {foto_url}")

        return "\n".join(linhas)

    @staticmethod
    def _carregar_bytes_foto(foto_url: str):
        """Retorna (bytes, mime_type, filename) da foto local ou URL, ou None se indisponível."""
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
                nome = os.path.basename(url_sem_query) or "item.jpg"
                if "." not in nome:
                    nome += ".jpg"
                mime = content_type if content_type.startswith("image/") else (mimetypes.guess_type(nome)[0] or "image/jpeg")
                return dados, mime, nome
            except Exception as ex:
                print(f"[INVENTARIO SHARE AVISO] Falha ao baixar foto '{url}': {ex}")
                return None
        if os.path.exists(url):
            try:
                with open(url, "rb") as f:
                    dados = f.read()
                nome = os.path.basename(url) or "item.jpg"
                mime = mimetypes.guess_type(nome)[0] or "image/jpeg"
                return dados, mime, nome
            except Exception as ex:
                print(f"[INVENTARIO SHARE AVISO] Falha ao ler foto local '{url}': {ex}")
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

    async def compartilhar_item(self, item: dict):
        eh_android = getattr(self.main_page, "platform", None) == ft.PagePlatform.ANDROID
        foto_url = (item.get("foto_url") or "").strip()

        if eh_android and foto_url:
            dados_foto = self._carregar_bytes_foto(foto_url)
            if dados_foto:
                img_bytes, mime_type, nome_arquivo = dados_foto
                mensagem = self.montar_mensagem_item(item, incluir_url_foto=False)
                try:
                    share = self._obter_share_service()
                    arquivo = ft.ShareFile.from_bytes(
                        img_bytes,
                        mime_type=mime_type,
                        name=nome_arquivo,
                    )
                    await share.share_files(
                        [arquivo],
                        title=item["nome_item"],
                        text=mensagem,
                    )
                    return
                except Exception as ex:
                    print(f"[INVENTARIO SHARE AVISO] Falha ao compartilhar foto via ft.Share: {ex}")

        # Desktop ou fallback Android sem foto / falha de download
        mensagem_wa = self.montar_mensagem_item(item, incluir_url_foto=True)
        await self._abrir_whatsapp_texto(mensagem_wa)

    def formatar_valor(self, e):
        nums = re.sub(r'\D', '', e.control.value)
        if not nums:
            e.control.value = "R$ 0,00"
        else:
            valor = int(nums) / 100
            valor_str = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            e.control.value = f"R$ {valor_str}"
        e.control.update()

    async def escolher_foto(self, e):
        files = await self.file_picker.pick_files(allow_multiple=False, file_type=ft.FilePickerFileType.IMAGE)
        if files:
            self.caminho_foto_temp = files[0].path
            self.preview_foto.src = os.path.abspath(self.caminho_foto_temp)
            self.preview_foto.visible = True
            self.main_page.update()

    def abrir_formulario(self, e, item=None):
        try: self.main_page.pop_dialog()
        except Exception: pass

        self.caminho_foto_temp = item.get('foto_url', '') if item else ""
        self.composicao_kit_temp = self.db.obter_composicao_kit(item['id']) if item and item['is_kit'] else []

        nome = ft.TextField(label="Nome do Item", value=item['nome_item'] if item else "")
        categoria = ft.TextField(label="Categoria", value=item['categoria'] if item else "Decoração")
        qtd = ft.TextField(label="Quantidade Total", value=str(item['quantidade_total']) if item else "1", keyboard_type=ft.KeyboardType.NUMBER)
        
        valor_inicial = "R$ 0,00"
        if item and item.get('valor_aluguel'):
            v_str = f"{item['valor_aluguel']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            valor_inicial = f"R$ {v_str}"
        valor_field = ft.TextField(label="Valor de Aluguel", value=valor_inicial, on_change=self.formatar_valor, keyboard_type=ft.KeyboardType.NUMBER)

        status_dd = ft.Dropdown(
            label="Status",
            options=[ft.DropdownOption(key="Normal", text="Normal"), ft.DropdownOption(key="Manutenção", text="Em Manutenção")],
            value=item['status_conservacao'] if item else "Normal"
        )
        
        preview_src = ""
        if self.caminho_foto_temp:
            preview_src = self.caminho_foto_temp if self.caminho_foto_temp.startswith("http") else os.path.abspath(self.caminho_foto_temp)

        self.preview_foto = ft.Image(
            src=preview_src, 
            width=100, height=100, fit=ft.BoxFit.COVER, border_radius=10,
            visible=bool(preview_src)
        )
        
        btn_foto = ft.Button(
            "Selecionar Foto", 
            icon=ft.Icons.CAMERA_ALT, 
            on_click=self.escolher_foto,
            bgcolor=ft.Colors.BLUE_50, color=ft.Colors.BLUE_900
        )

        # --- FUNÇÃO SALVAR SÍNCRONA (SEMPRE ITEM SOLTO: is_kit = 0) ---
        def salvar(e):
            if not nome.value:
                nome.error_text = "O nome é obrigatório"
                self.main_page.update()
                return

            caminho_final_foto = self.caminho_foto_temp
            erro_upload_msg = None

            if self.caminho_foto_temp and not self.caminho_foto_temp.startswith("http") and os.path.exists(self.caminho_foto_temp):
                btn_salvar.content = "Enviando Foto..."
                btn_salvar.disabled = True
                self.main_page.update()

                try:
                    # Chamada Síncrona (sem async/await)
                    url_cloudinary = upload_foto(self.caminho_foto_temp)
                    if url_cloudinary:
                        caminho_final_foto = url_cloudinary
                except Exception as ex:
                    print(f"[INVENTARIO ERRO] Falha no upload da foto '{self.caminho_foto_temp}': {ex}")
                    traceback.print_exc()
                    logger.exception("Falha ao enviar foto do item '%s'", nome.value)
                    erro_upload_msg = resumir_erro_upload(ex)
                    # Offline-first: mantém o caminho local da foto para sincronizar depois
                    caminho_final_foto = self.caminho_foto_temp
                finally:
                    btn_salvar.content = "Salvar"
                    btn_salvar.disabled = False

            valor_limpo = valor_field.value.replace("R$ ", "").replace(".", "").replace(",", ".")
            try: valor_float = float(valor_limpo)
            except ValueError: valor_float = 0.0

            try: qtd_int = int(qtd.value)
            except (ValueError, TypeError): qtd_int = 1

            dados = {
                "id": item['id'] if item else None,
                "nome_item": nome.value,
                "categoria": categoria.value,
                "quantidade_total": qtd_int,
                "status_conservacao": status_dd.value,
                "is_kit": 0,
                "valor_aluguel": valor_float,
                "foto_url": caminho_final_foto
            }

            self.db.salvar_inventario(dados)

            self.main_page.pop_dialog()
            self.carregar_inventario() # Atualiza a lista

            if erro_upload_msg:
                self.main_page.show_dialog(
                    ft.AlertDialog(
                        title=ft.Text("Salvo localmente (foto pendente)"),
                        content=ft.Text(
                            "O item foi salvo no dispositivo com a foto local para sincronizar depois.\n\n"
                            f"Motivo do erro no envio:\n{erro_upload_msg}"
                        ),
                        actions=[
                            ft.TextButton("OK", on_click=lambda _: self.main_page.pop_dialog())
                        ],
                    )
                )

            # FORÇA A ATUALIZAÇÃO DA TELA APÓS O UPLOAD E SALVAMENTO
            self.main_page.update() 

        btn_salvar = ft.Button(content="Salvar", on_click=salvar, bgcolor=PRIMARY, color=ft.Colors.WHITE)

        dialog = ft.AlertDialog(
            title=ft.Text("Editar Item" if item else "Novo Item"),
            content=ft.Column([
                ft.Row([self.preview_foto], alignment=ft.MainAxisAlignment.CENTER),
                btn_foto,
                nome, categoria, qtd,
                valor_field,
                status_dd,
            ], tight=True, scroll=ft.ScrollMode.AUTO),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                btn_salvar
            ]
        )
        
        self.main_page.show_dialog(dialog)

    def abrir_montador_kit(self, cb_is_kit, valor_field, btn_kit, txt_composicao):
        # ... O código desta função permanece exatamente igual ...
        # (Basta copiar do arquivo anterior)
        moveis = self.db.obter_moveis_para_kit()
        if not moveis:
            self.main_page.show_dialog(ft.AlertDialog(title=ft.Text("Aviso"), content=ft.Text("Cadastre móveis normais primeiro.")))
            return

        quantidades = {m['id']: 0 for m in moveis}
        for comp in self.composicao_kit_temp:
            if comp['item_id'] in quantidades:
                quantidades[comp['item_id']] = comp['quantidade']

        textos_qtd = {}

        def alterar_qtd(item_id, delta):
            quantidades[item_id] = max(0, quantidades[item_id] + delta)
            textos_qtd[item_id].value = str(quantidades[item_id])
            self.main_page.update()

        lista_add = ft.ListView(expand=True, spacing=10)
        for movel in moveis:
            txt_qtd = ft.Text(str(quantidades[movel['id']]), size=16, width=30, text_align=ft.TextAlign.CENTER, weight=ft.FontWeight.BOLD)
            textos_qtd[movel['id']] = txt_qtd
            valor_fmt = f"R$ {(movel.get('valor_aluguel') or 0.0):.2f}".replace('.', ',')
            linha = ft.Container(
                content=ft.Row([
                    ft.Column([
                        ft.Text(movel['nome_item'], weight=ft.FontWeight.BOLD),
                        ft.Text(f"{valor_fmt} | Estoque: {movel['quantidade_total']}", size=12, color=ft.Colors.GREY_700)
                    ], expand=True, spacing=2),
                    ft.Row([
                        ft.IconButton(icon=ft.Icons.REMOVE_CIRCLE_OUTLINE, icon_color=ft.Colors.RED_400, on_click=lambda e, i=movel['id']: alterar_qtd(i, -1)),
                        txt_qtd,
                        ft.IconButton(icon=ft.Icons.ADD_CIRCLE_OUTLINE, icon_color=ft.Colors.GREEN_600, on_click=lambda e, i=movel['id']: alterar_qtd(i, 1)),
                    ], spacing=0)
                ]),
                padding=10, bgcolor=ft.Colors.GREY_50, border_radius=8, border=ft.Border.all(1, ft.Colors.GREY_300)
            )
            lista_add.controls.append(linha)

        def confirmar_composicao(e):
            self.composicao_kit_temp = []
            for m in moveis:
                if quantidades[m['id']] > 0:
                    self.composicao_kit_temp.append({
                        'item_id': m['id'],
                        'nome_item': m['nome_item'],
                        'quantidade': quantidades[m['id']],
                        'valor_aluguel': m.get('valor_aluguel', 0.0)
                    })
            
            self.main_page.pop_dialog()
            
            if self.composicao_kit_temp:
                total = sum(i['valor_aluguel'] * i['quantidade'] for i in self.composicao_kit_temp)
                valor_field.value = f"R$ {total:.2f}".replace('.', ',')
                btn_kit.text = "Editar Composição do Kit"
                qtd_total_itens = sum(i['quantidade'] for i in self.composicao_kit_temp)
                txt_composicao.value = f"{qtd_total_itens} itens no Kit"
                txt_composicao.visible = True
            else:
                btn_kit.text = "Montar Composição do Kit"
                txt_composicao.visible = False
                
            self.main_page.update()

        dialog = ft.AlertDialog(
            title=ft.Text("Composição do Kit"),
            content=ft.Container(
                content=ft.Column([
                    ft.Text("Selecione os móveis que compõem este Kit:", size=14, color=ft.Colors.GREY_600),
                    lista_add
                ]),
                width=400, height=400
            ),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Salvar Composição", on_click=confirmar_composicao, bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE)
            ]
        )
        
        self.main_page.show_dialog(dialog)

    def excluir_item(self, item):
        try: self.main_page.pop_dialog()
        except Exception: pass

        def deletar(e):
            # Se a foto for local, apaga o arquivo. Se for da nuvem, ignora.
            if item.get('foto_url') and not item['foto_url'].startswith("http") and os.path.exists(item['foto_url']):
                try: os.remove(item['foto_url'])
                except: pass
            
            # Chama a nova função do banco que registra a fila de sync
            self.db.deletar_inventario(item['id']) 
            
            self.main_page.pop_dialog()
            self.carregar_inventario()

        dialog = ft.AlertDialog(
            title=ft.Text("Excluir Item"),
            content=ft.Text(f"Tem certeza que deseja excluir {item['nome_item']}?"),
            actions=[
                ft.TextButton("Cancelar", on_click=lambda e: self.main_page.pop_dialog()),
                ft.Button("Excluir", on_click=deletar, bgcolor=ft.Colors.RED_600, color=ft.Colors.WHITE)
            ]
        )
        self.main_page.show_dialog(dialog)