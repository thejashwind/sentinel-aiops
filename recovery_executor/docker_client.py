"""Safe Docker container control client for SENTINEL.

Supports either a restricted Docker Socket Proxy (DOCKER_PROXY_URL) or
the local Docker CLI using fixed argument lists (shell=False). Never accepts
arbitrary shell commands or non-allowlisted container names.
"""

import os
import shutil
import subprocess

import requests

from recovery_executor.allowlist import get_allowed_containers


class DockerRestartClient:
    """Restarts only allowlisted Docker containers safely."""

    def __init__(self, proxy_url: str | None = None) -> None:
        self.proxy_url = (
            proxy_url if proxy_url is not None else os.getenv("DOCKER_PROXY_URL", "")
        ).strip().rstrip("/")

    def restart_container(self, container_name: str) -> dict[str, object]:
        """Restart an allowlisted container via Docker Socket Proxy or Docker CLI."""
        allowed = get_allowed_containers()
        if container_name not in allowed:
            raise PermissionError(
                f"Container {container_name!r} is not in allowed containers {sorted(allowed)}"
            )

        if self.proxy_url:
            return self._restart_via_proxy(container_name)

        if shutil.which("docker"):
            return self._restart_via_cli(container_name)

        return {
            "success": False,
            "docker_available": False,
            "method": "none",
            "container_name": container_name,
            "detail": "Docker CLI is not installed and DOCKER_PROXY_URL is not configured.",
        }

    def _restart_via_proxy(self, container_name: str) -> dict[str, object]:
        url = f"{self.proxy_url}/containers/{container_name}/restart"
        try:
            response = requests.post(url, params={"t": 5}, timeout=30)
            if response.status_code in (200, 204):
                return {
                    "success": True,
                    "docker_available": True,
                    "method": "docker_socket_proxy",
                    "container_name": container_name,
                    "detail": f"Restarted container '{container_name}' via Docker socket proxy.",
                }
            return {
                "success": False,
                "docker_available": True,
                "method": "docker_socket_proxy",
                "container_name": container_name,
                "detail": f"Docker proxy returned HTTP {response.status_code}: {response.text}",
            }
        except requests.RequestException as exc:
            return {
                "success": False,
                "docker_available": True,
                "method": "docker_socket_proxy",
                "container_name": container_name,
                "detail": f"Docker proxy error: {exc}",
            }

    def _restart_via_cli(self, container_name: str) -> dict[str, object]:
        try:
            # Fixed argument list with shell=False prevents command injection.
            result = subprocess.run(
                ["docker", "restart", "--time", "5", container_name],
                capture_output=True,
                text=True,
                timeout=30,
                shell=False,
            )
            if result.returncode == 0:
                return {
                    "success": True,
                    "docker_available": True,
                    "method": "docker_cli",
                    "container_name": container_name,
                    "detail": f"Restarted Docker container '{container_name}'.",
                }
            return {
                "success": False,
                "docker_available": True,
                "method": "docker_cli",
                "container_name": container_name,
                "detail": (result.stderr or result.stdout or "Docker restart failed").strip(),
            }
        except (subprocess.SubprocessError, OSError) as exc:
            return {
                "success": False,
                "docker_available": True,
                "method": "docker_cli",
                "container_name": container_name,
                "detail": f"Docker CLI execution error: {exc}",
            }
