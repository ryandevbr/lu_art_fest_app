import flet as ft
from src.database.sqlite_manager import DatabaseManager
from src.views.evento_detalhes_view import EventoDetalhesView
from src.utils.theme import CARD_BG, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY
from datetime import datetime

class AgendaView(ft.Container):
    def __init__(self, app_page: ft.Page, db: DatabaseManager, on_mudar_conteudo):
        super().__init__()
        self.main_page = app_page
        self.db = db
        self.on_mudar_conteudo = on_mudar_conteudo
        self.expand = True
        
        self.lista_agenda = ft.ListView(expand=True, spacing=10, padding=10)

        self.content = ft.Column(
            [
                ft.Text("Agenda de Eventos", size=20, weight=ft.FontWeight.BOLD, color=TEXT_PRIMARY),
                ft.Divider(),
                self.lista_agenda
            ],
            expand=True
        )

        self.carregar_agenda()

    def carregar_agenda(self):
        self.lista_agenda.controls.clear()
        eventos = self.db.obter_eventos()
        
        if not eventos:
            self.lista_agenda.controls.append(ft.Text("Nenhum evento na agenda.", color=ft.Colors.GREY_500))
            self.main_page.update()
            return

        # Dicionário para agrupar eventos por Mês/Ano
        meses_pt = {
            1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
            5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
            9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
        }

        eventos_por_mes = {}

        for ev in eventos:
            data_str = ev['data_evento']
            if not data_str:
                continue
                
            # Converte a string para data (ex: "2026-12-01T12:00:00")
            try:
                data_obj = datetime.strptime(data_str[:10], "%Y-%m-%d")
                chave_mes = f"{meses_pt[data_obj.month]} de {data_obj.year}"
                data_formatada = data_obj.strftime("%d/%m/%Y")
            except ValueError:
                chave_mes = "Data Indefinida"
                data_formatada = data_str

            if chave_mes not in eventos_por_mes:
                eventos_por_mes[chave_mes] = []
            
            eventos_por_mes[chave_mes].append({
                "evento": ev,
                "data_formatada": data_formatada
            })

        # Constrói a lista na tela
        for mes, lista_evs in eventos_por_mes.items():
            # Adiciona o título do mês
            self.lista_agenda.controls.append(
                ft.Container(
                    content=ft.Text(mes, size=18, weight=ft.FontWeight.BOLD, color=PRIMARY),
                    padding=ft.Padding.only(top=15, bottom=5)
                )
            )

            # Adiciona os eventos daquele mês
            for item in lista_evs:
                ev = item["evento"]
                data_fmt = item["data_formatada"]
                
                # Cor do status
                cor_status = ft.Colors.GREEN if ev['status'] == 'Confirmado' else ft.Colors.BLUE if ev['status'] == 'Orçamento' else ft.Colors.GREY

                card = ft.Container(
                    content=ft.Row([
                        # Coluna com o dia
                        ft.Container(
                            content=ft.Column([
                                ft.Text(data_fmt[:2], size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.WHITE),
                                ft.Text(data_fmt[3:5], size=12, color=ft.Colors.WHITE),
                            ], alignment=ft.MainAxisAlignment.CENTER, spacing=0),
                            bgcolor=cor_status,
                            width=50,
                            height=50,
                            border_radius=10,
                            alignment=ft.Alignment.CENTER
                        ),
                        # Info do evento
                        ft.Column([
                            ft.Text(f"{ev['tipo_nome']}", weight=ft.FontWeight.BOLD, size=16),
                            ft.Text(f"Cliente: {ev['cliente_nome']}", size=12, color=ft.Colors.GREY_700),
                            ft.Text(f"Status: {ev['status']}", size=11, color=cor_status, weight=ft.FontWeight.BOLD)
                        ], expand=True, spacing=2)
                    ]),
                    padding=10,
                    bgcolor=CARD_BG,
                    border_radius=10,
                    border=ft.Border.all(1, CARD_BORDER),
                    on_click=lambda e, evento=ev: self.abrir_detalhes(evento)
                )
                self.lista_agenda.controls.append(card)

        self.main_page.update()

    def abrir_detalhes(self, evento):
        # Abre os detalhes do evento (mesmo componente da aba Eventos)
        tela_detalhes = EventoDetalhesView(self.main_page, self.db, evento, self.voltar_para_agenda)
        self.on_mudar_conteudo(tela_detalhes)
        self.main_page.floating_action_button = None
        self.main_page.update()

    def voltar_para_agenda(self):
        # Recria a agenda
        tela_agenda = AgendaView(self.main_page, self.db, self.on_mudar_conteudo)
        self.on_mudar_conteudo(tela_agenda)
        self.main_page.update()