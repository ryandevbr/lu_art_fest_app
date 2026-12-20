import asyncio
import json
import re
import urllib.request
import webbrowser
import flet as ft
from src.utils.theme import BG_COLOR, CARD_BORDER, PRIMARY, TEXT_PRIMARY, TEXT_SECONDARY

APP_VERSION = "1.0.1"
GITHUB_REPO = "ryandevbr/lu_art_fest_app"


def parse_version(tag: str) -> tuple:
    """Converte 'v1.1.0' ou '1.1.0' em tupla numérica (1, 1, 0)."""
    limpa = (tag or "").strip().lstrip("vV")
    partes = re.findall(r"\d+", limpa)
    if not partes:
        return (0,)
    return tuple(int(p) for p in partes)


def _buscar_ultima_release_sync(repo: str = GITHUB_REPO) -> dict:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"LuArtFestApp/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extrair_url_apk(release: dict) -> str:
    for asset in release.get("assets") or []:
        nome = (asset.get("name") or "").lower()
        if nome.endswith(".apk") and asset.get("browser_download_url"):
            return asset["browser_download_url"]
    return release.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases/latest"


async def _abrir_url_download(page: ft.Page, url: str):
    try:
        if hasattr(page, "launch_url"):
            await page.launch_url(url)
        else:
            await ft.UrlLauncher().launch_url(url)
    except Exception:
        webbrowser.open(url)


async def verificar_atualizacao(page: ft.Page, manual: bool = False):
    """Verifica a última release no GitHub e exibe AlertDialog se houver versão mais nova."""
    try:
        release = await asyncio.to_thread(_buscar_ultima_release_sync, GITHUB_REPO)
    except Exception as ex:
        print(f"[UPDATER AVISO] Não foi possível verificar atualizações: {ex}")
        if manual:
            page.show_dialog(
                ft.SnackBar(
                    content=ft.Text("Não foi possível verificar atualizações agora.", color=ft.Colors.WHITE),
                    bgcolor=ft.Colors.ORANGE_800,
                )
            )
            page.update()
        return

    tag_name = (release.get("tag_name") or "").strip()
    if not tag_name:
        return

    nova_versao = tag_name.lstrip("vV")
    if parse_version(tag_name) <= parse_version(APP_VERSION):
        if manual:
            page.show_dialog(
                ft.SnackBar(
                    content=ft.Text(f"Você já está na versão mais recente (v{APP_VERSION}).", color=ft.Colors.WHITE),
                    bgcolor=ft.Colors.GREEN_700,
                )
            )
            page.update()
        return

    apk_url = _extrair_url_apk(release)
    notas = (release.get("body") or "").strip() or "Melhorias gerais de desempenho e correções."

    async def baixar_atualizacao(e):
        try:
            page.pop_dialog()
        except Exception:
            pass
        await _abrir_url_download(page, apk_url)

    dialog = ft.AlertDialog(
        title=ft.Row(
            [
                ft.Icon(ft.Icons.SYSTEM_UPDATE, color=PRIMARY, size=24),
                ft.Text(
                    f"Nova versão disponível! (v{nova_versao})",
                    size=17,
                    weight=ft.FontWeight.BOLD,
                    color=TEXT_PRIMARY,
                    expand=True,
                ),
            ],
            spacing=8,
        ),
        content=ft.Container(
            content=ft.Column(
                [
                    ft.Text(
                        f"Versão instalada: v{APP_VERSION} → Nova versão: v{nova_versao}",
                        size=12,
                        color=TEXT_SECONDARY,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.Divider(color=CARD_BORDER),
                    ft.Container(
                        content=ft.Column(
                            [ft.Text(notas, size=13, color=TEXT_PRIMARY)],
                            scroll=ft.ScrollMode.AUTO,
                        ),
                        bgcolor=BG_COLOR,
                        border=ft.Border.all(1, CARD_BORDER),
                        border_radius=8,
                        padding=10,
                        height=160,
                    ),
                ],
                tight=True,
                spacing=8,
            ),
            width=360,
        ),
        actions=[
            ft.TextButton("Depois", on_click=lambda _: page.pop_dialog()),
            ft.Button(
                content="Atualizar Agora",
                icon=ft.Icons.DOWNLOAD,
                bgcolor=PRIMARY,
                color=ft.Colors.WHITE,
                on_click=baixar_atualizacao,
            ),
        ],
    )
    page.show_dialog(dialog)
    page.update()
