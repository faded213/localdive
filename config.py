"""Configuration is process-local: no secret or user path is stored in source."""
import ipaddress
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

class ConfigError(ValueError):
    """Fixed user-facing configuration error; never echo a supplied URL or token."""

@dataclass(frozen=True)
class Settings:
    base_url: str
    model: str
    api_key: str = field(repr=False)
    remote: bool = False
    reasoning_effort: str = ''

    def headers(self):
        return {'Authorization': 'Bearer ' + self.api_key} if self.api_key else {}

def load_settings(environ=None):
    env = os.environ if environ is None else environ
    base = env.get('LOCALDIVE_BASE_URL', 'http://127.0.0.1:8080/v1').strip().rstrip('/')
    try:
        parts = urlsplit(base)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise ConfigError('模型接口地址无效') from None
    if (parts.scheme not in ('http','https') or not host or port==0 or parts.username is not None or
        parts.password is not None or parts.query or parts.fragment or not base.isascii() or
        any(ord(ch)<33 for ch in base) or '\\' in base):
        raise ConfigError('接口必须是有效的 HTTP(S) API 基地址，禁止内嵌凭据、查询或片段')
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host.lower() == 'localhost'
    if not loopback and env.get('LOCALDIVE_ALLOW_REMOTE') != '1':
        raise ConfigError('非本机接口未启用：全屏图像可能离开本机')
    if not loopback and parts.scheme != 'https':
        raise ConfigError('远程接口必须使用 HTTPS')
    model = env.get('LOCALDIVE_MODEL','').strip()
    key = env.get('LOCALDIVE_API_KEY','').strip()
    if any(ord(ch)<33 or ord(ch)>126 for ch in key):
        raise ConfigError('API 密钥包含不合法字符')
    effort = env.get('LOCALDIVE_REASONING_EFFORT','').strip()
    if effort and effort not in ('none','minimal','low','medium','high','xhigh'):
        raise ConfigError('推理强度参数不受支持')
    return Settings(base,model,key,not loopback,effort)
