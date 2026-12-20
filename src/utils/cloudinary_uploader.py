import logging
import os
import traceback
from pathlib import Path

import cloudinary
import cloudinary.uploader

logger = logging.getLogger(__name__)

# Fallback embutido para ambientes onde o .env não é carregado (ex: APK Android)
_FALLBACK_CLOUD_NAME = "b03mcq4c"
_FALLBACK_API_KEY = "389116239319868"
_FALLBACK_API_SECRET = "3dSyHou6KDJUL4mQXWCiIBFEAhk"


def _carregar_env():
    """Carrega o .env da raiz do projeto (independente do diretório atual)."""
    try:
        from dotenv import load_dotenv

        env_raiz = Path(__file__).resolve().parents[2] / ".env"
        if env_raiz.exists():
            load_dotenv(dotenv_path=env_raiz, override=False)
        else:
            load_dotenv(override=False)
    except Exception as e:
        print(f"[CLOUDINARY AVISO] Não foi possível carregar .env via python-dotenv: {e}")


def _configurar_cloudinary():
    _carregar_env()

    cloud_name = (os.getenv("CLOUDINARY_CLOUD_NAME") or _FALLBACK_CLOUD_NAME).strip()
    api_key = (os.getenv("CLOUDINARY_API_KEY") or _FALLBACK_API_KEY).strip()
    api_secret = (os.getenv("CLOUDINARY_API_SECRET") or _FALLBACK_API_SECRET).strip()

    if not cloud_name or not api_key or not api_secret:
        raise RuntimeError(
            "Credenciais do Cloudinary ausentes. Verifique o arquivo .env ou variáveis de ambiente."
        )

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )


def resumir_erro_upload(exc: Exception, max_len: int = 160) -> str:
    """Retorna um resumo legível do erro para exibição na interface."""
    msg = str(exc).strip() or exc.__class__.__name__
    msg = " ".join(msg.split())
    if len(msg) > max_len:
        msg = msg[: max_len - 3] + "..."
    return f"{exc.__class__.__name__}: {msg}"


def upload_foto(caminho_arquivo: str) -> str:
    """Envia a foto ao Cloudinary e retorna a secure_url. Lança exceção em caso de falha."""
    try:
        if not caminho_arquivo or not os.path.exists(caminho_arquivo):
            raise FileNotFoundError(f"Arquivo de imagem não encontrado: {caminho_arquivo!r}")

        _configurar_cloudinary()

        resultado = cloudinary.uploader.upload(
            caminho_arquivo,
            folder="luartfest_inventario",
            resource_type="image",
        )
        secure_url = resultado.get("secure_url")
        if not secure_url:
            raise RuntimeError(f"Resposta do Cloudinary sem 'secure_url': {resultado}")
        return secure_url
    except Exception as e:
        print(f"[CLOUDINARY ERRO] Falha ao fazer upload da imagem '{caminho_arquivo}': {e}")
        traceback.print_exc()
        logger.exception("Falha ao fazer upload da imagem '%s' para o Cloudinary", caminho_arquivo)
        raise