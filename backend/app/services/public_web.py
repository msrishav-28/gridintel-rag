"""Fetch public content through validated addresses, with bounded redirects and body size."""

import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx


async def fetch_public(url: str, limit: int = 8 * 1024 * 1024) -> httpx.Response:
    async with asyncio.timeout(35), httpx.AsyncClient(trust_env=False, timeout=10) as client:
        for _ in range(6):
            parsed = urlsplit(url)
            host = parsed.hostname
            if parsed.scheme not in {"https", "http"} or not host or parsed.username or parsed.password:
                raise ValueError("Expected a public HTTP or HTTPS address")
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            if port not in {80, 443}:
                raise ValueError("Only standard web ports are supported")
            addresses = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
            ips = [ipaddress.ip_address(row[4][0]) for row in addresses]
            if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
                raise ValueError("Destination must be a public server")
            original = httpx.URL(url)
            # A public host can have multiple A/AAAA records whose routes differ.
            destinations = list(dict.fromkeys(ips))
            for index, address in enumerate(destinations):
                target = original.copy_with(host=str(address))
                try:
                    async with client.stream(
                        "GET", target, headers={"Host": original.netloc.decode(), "User-Agent": "GridIntel/1.0"},
                        extensions={"sni_hostname": original.raw_host.decode()},
                    ) as response:
                        if response.is_redirect:
                            url = urljoin(url, response.headers["location"])
                            break
                        data = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=65536):
                            if len(data) + len(chunk) > limit:
                                raise ValueError("Source exceeds the download limit")
                            data.extend(chunk)
                        return httpx.Response(response.status_code, content=bytes(data),
                                              headers={"content-type": response.headers.get("content-type", "")},
                                              request=httpx.Request("GET", original))
                except (httpx.ConnectTimeout, httpx.ConnectError):
                    if index == len(destinations) - 1:
                        raise
    raise ValueError("Too many redirects")
