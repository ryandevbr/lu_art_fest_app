import os
import platform
import subprocess
import webbrowser
import flet as ft


def _obter_share_service(page: ft.Page) -> ft.Share:
    """Retorna uma instância única de ft.Share registrada em page.services."""
    share_existente = getattr(page, "_share_service", None)
    if isinstance(share_existente, ft.Share):
        return share_existente

    services = getattr(page, "services", None)
    if services is not None:
        for svc in services:
            if isinstance(svc, ft.Share):
                page._share_service = svc
                return svc
        share = ft.Share()
        services.append(share)
        page._share_service = share
        try:
            page.update()
        except Exception:
            pass
        return share

    share = ft.Share()
    page._share_service = share
    return share


def _obter_file_picker(page: ft.Page) -> ft.FilePicker:
    """Retorna uma instância única de ft.FilePicker registrada em page.services."""
    fp_existente = getattr(page, "_file_picker_service", None)
    if isinstance(fp_existente, ft.FilePicker):
        return fp_existente

    services = getattr(page, "services", None)
    if services is not None:
        for svc in services:
            if isinstance(svc, ft.FilePicker):
                page._file_picker_service = svc
                return svc
        fp = ft.FilePicker()
        services.append(fp)
        page._file_picker_service = fp
        try:
            page.update()
        except Exception:
            pass
        return fp

    fp = ft.FilePicker()
    page._file_picker_service = fp
    return fp


async def _abrir_url(page: ft.Page, url: str):
    if hasattr(page, "launch_url"):
        await page.launch_url(url)
    else:
        launcher = ft.UrlLauncher()
        await launcher.launch_url(url)


def _mostrar_erro(page: ft.Page, titulo: str, mensagem: str):
    page.show_dialog(
        ft.AlertDialog(
            title=ft.Text(titulo),
            content=ft.Text(mensagem),
            actions=[ft.TextButton("OK", on_click=lambda _: page.pop_dialog())],
        )
    )
    page.update()


async def abrir_ou_salvar_pdf(page: ft.Page, caminho_local: str = None, url_publica: str = None):
    """No Android compartilha o PDF via menu nativo (ft.Share) com fallbacks; no Desktop abre no leitor padrão."""
    url_limpa = (url_publica or "").strip()
    caminho_limpo = os.path.abspath(caminho_local) if caminho_local else ""
    eh_android = getattr(page, "platform", None) == ft.PagePlatform.ANDROID

    # --- FLUXO ANDROID ---
    if eh_android:
        if caminho_limpo and os.path.exists(caminho_limpo):
            nome_arquivo = os.path.basename(caminho_limpo)
            with open(caminho_limpo, "rb") as f:
                pdf_bytes = f.read()

            # 1. Tentativa principal: Menu nativo de compartilhamento (WhatsApp, Drive, etc.)
            try:
                share = _obter_share_service(page)
                arquivo = ft.ShareFile.from_bytes(
                    pdf_bytes,
                    mime_type="application/pdf",
                    name=nome_arquivo,
                )
                await share.share_files(
                    [arquivo],
                    title=nome_arquivo,
                    text="Segue o documento em PDF - Lu Art' Fest",
                )
                return
            except Exception as ex_share:
                print(f"[PDF ANDROID AVISO] Falha ao compartilhar via ft.Share: {ex_share}")

            # 2. Fallback: abrir URL pública no navegador (se houver)
            if url_limpa.startswith("http"):
                try:
                    await _abrir_url(page, url_limpa)
                    page.show_dialog(
                        ft.SnackBar(
                            content=ft.Text("Abrindo PDF no navegador...", color=ft.Colors.WHITE),
                            bgcolor=ft.Colors.BLUE_700,
                        )
                    )
                    page.update()
                    return
                except Exception as ex_url:
                    print(f"[PDF ANDROID AVISO] Falha no fallback launch_url '{url_limpa}': {ex_url}")

            # 3. Fallback final: salvar via FilePicker
            try:
                file_picker = _obter_file_picker(page)
                destino = await file_picker.save_file(
                    dialog_title="Salvar PDF",
                    file_name=nome_arquivo,
                    allowed_extensions=["pdf"],
                    src_bytes=pdf_bytes,
                )
                if destino:
                    page.show_dialog(
                        ft.SnackBar(
                            content=ft.Text("PDF salvo com sucesso!", color=ft.Colors.WHITE),
                            bgcolor=ft.Colors.GREEN_700,
                        )
                    )
                    page.update()
            except Exception as ex_fp:
                _mostrar_erro(
                    page,
                    "Erro ao compartilhar/salvar PDF",
                    f"O PDF foi gerado, mas não foi possível compartilhar nem salvar no Android: {ex_fp}",
                )
            return

        # Sem arquivo local (ex: contrato salvo apenas na nuvem)
        if url_limpa.startswith("http"):
            try:
                await _abrir_url(page, url_limpa)
                page.show_dialog(
                    ft.SnackBar(
                        content=ft.Text("Abrindo PDF no navegador...", color=ft.Colors.WHITE),
                        bgcolor=ft.Colors.BLUE_700,
                    )
                )
                page.update()
            except Exception as ex:
                _mostrar_erro(
                    page,
                    "Erro ao abrir URL",
                    f"Não foi possível abrir o PDF na nuvem:\n{ex}",
                )
            return

        _mostrar_erro(
            page,
            "Arquivo não encontrado",
            "O PDF não foi encontrado no dispositivo para compartilhamento.",
        )
        return

    # --- FLUXO DESKTOP (Windows / macOS / Linux) ---
    if caminho_limpo and os.path.exists(caminho_limpo):
        try:
            sistema = platform.system()
            if sistema == "Windows":
                os.startfile(caminho_limpo)
            elif sistema == "Darwin":
                subprocess.call(("open", caminho_limpo))
            else:
                subprocess.call(("xdg-open", caminho_limpo))
            return
        except Exception as ex:
            _mostrar_erro(
                page,
                "Erro ao abrir PDF",
                f"PDF gerado, mas não foi possível abrir: {ex}",
            )
            return

    if url_limpa.startswith("http"):
        try:
            await _abrir_url(page, url_limpa)
        except Exception as ex:
            try:
                webbrowser.open(url_limpa)
            except Exception:
                _mostrar_erro(
                    page,
                    "Erro ao abrir URL",
                    f"Não foi possível abrir o PDF na nuvem:\n{ex}",
                )
        return

    _mostrar_erro(
        page,
        "Arquivo não encontrado",
        f"O arquivo PDF não foi encontrado{f' em: {caminho_limpo}' if caminho_limpo else '.'}",
    )
