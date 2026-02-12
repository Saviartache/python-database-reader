"""Active Directory user resolver via LDAP (implements IUserResolver)."""

from __future__ import annotations

import threading
import os
import socket
from typing import Optional

from ...core.interfaces import IUserResolver
from ...core.logger import get_logger
from ...config.constants import LDAP_ATTRIBUTES, LDAP_ESCAPE_MAP

try:
    from ldap3 import Server, Connection, ALL, NTLM

    try:
        from Crypto.Hash import MD4  # noqa: F401

        MD4_AVAILABLE = True
    except ImportError:
        try:
            import hashlib

            hashlib.new("md4", b"test")
            MD4_AVAILABLE = True
        except (ValueError, TypeError):
            MD4_AVAILABLE = False
    LDAP3_AVAILABLE = True
except ImportError:
    LDAP3_AVAILABLE = False
    MD4_AVAILABLE = False


class ADManager(IUserResolver):
    """Manages LDAP connections and resolves account names to FIO."""

    def __init__(
        self,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self.logger = get_logger("infrastructure.ad_manager")
        self._ad_connection: Optional[Connection] = None
        self._ad_lock = threading.RLock()
        self._ad_available: Optional[bool] = None
        self._ad_username = username
        self._ad_password = password
        self.logger.info("ADManager initialised")

    # -- IUserResolver ---------------------------------------------------------

    def get_user_fio(self, account_name: str) -> Optional[str]:
        if not account_name or not account_name.strip():
            return None
        account_name = account_name.strip()
        if not LDAP3_AVAILABLE:
            return None
        if not self.is_available():
            return None
        try:
            conn = self._get_connection()
            if not conn:
                self._ad_available = False
                return None
            fio = self._search_user_in_ad(conn, account_name)
            if fio:
                self.logger.info(f"AD resolved: {account_name} -> {fio}")
            return fio
        except Exception as exc:
            self.logger.error(f"AD lookup error for {account_name}: {exc}", exc_info=True)
            self._ad_available = False
            return None

    def is_available(self) -> bool:
        if self._ad_available is False:
            return False
        if self._ad_connection and self._ad_connection.bound:
            return True
        if self._ad_available is None:
            conn = self._get_connection()
            if conn and conn.bound:
                self._ad_available = True
                return True
            self._ad_available = False
            return False
        return self._ad_available

    def disconnect(self) -> None:
        if self._ad_connection:
            try:
                self._ad_connection.unbind()
            except Exception:
                pass
            self._ad_connection = None

    # -- Credential management -------------------------------------------------

    def set_credentials(self, username: str, password: str) -> None:
        self._ad_username = username
        self._ad_password = password
        self._close_connection()
        self._ad_available = None

    # -- Internal --------------------------------------------------------------

    def _close_connection(self) -> None:
        if self._ad_connection:
            try:
                self._ad_connection.unbind()
            except Exception:
                pass
            self._ad_connection = None

    def _get_domain(self) -> Optional[str]:
        fqdn = socket.getfqdn()
        if "." in fqdn:
            domain = ".".join(fqdn.split(".")[1:])
            return domain
        domain_dns = os.environ.get("USERDNSDOMAIN")
        if domain_dns:
            return domain_dns.lower()
        self.logger.warning("Cannot determine AD domain")
        return None

    def _create_server(self, domain: str) -> Optional[Server]:
        if not LDAP3_AVAILABLE:
            return None
        try:
            return Server(domain, get_info=ALL)
        except Exception as exc:
            self.logger.error(f"Server creation failed: {exc}", exc_info=True)
            return None

    def _create_ntlm_connection(self, server: Server) -> Optional[Connection]:
        if not LDAP3_AVAILABLE:
            return None
        if not self._ad_username or not self._ad_password:
            return None
        if not MD4_AVAILABLE:
            self.logger.warning("MD4 unavailable — install pycryptodome for NTLM")
            return None
        try:
            conn = Connection(
                server,
                user=self._ad_username,
                password=self._ad_password,
                authentication=NTLM,
                auto_bind=True,
            )
            if conn.bound:
                self.logger.info(f"NTLM connection established: {server.host}")
                return conn
            return None
        except Exception as exc:
            self.logger.error(f"NTLM connect failed: {exc}", exc_info=True)
            return None

    def _get_connection(self) -> Optional[Connection]:
        if not LDAP3_AVAILABLE:
            return None
        if self._ad_connection and self._ad_connection.bound:
            return self._ad_connection
        try:
            with self._ad_lock:
                if self._ad_connection and self._ad_connection.bound:
                    return self._ad_connection
                domain = self._get_domain()
                if not domain:
                    return None
                server = self._create_server(domain)
                if not server:
                    return None
                conn = self._create_ntlm_connection(server)
                if conn:
                    self._ad_connection = conn
                    return conn
                self._ad_available = False
                return None
        except Exception as exc:
            self.logger.error(f"Connection error: {exc}", exc_info=True)
            self._ad_available = False
            return None

    def _get_search_base(self, conn: Connection) -> Optional[str]:
        if not LDAP3_AVAILABLE:
            return None
        # Try server info first
        try:
            if hasattr(conn.server, "info") and conn.server.info and hasattr(conn.server.info, "other"):
                sb = conn.server.info.other.get("defaultNamingContext", [""])[0]
                if sb:
                    return sb
                sb = conn.server.info.other.get("rootDomainNamingContext", [""])[0]
                if sb:
                    return sb
        except Exception:
            pass
        # Fallback: derive from environment / FQDN
        domain_dns = os.environ.get("USERDNSDOMAIN", "")
        if domain_dns:
            return ",".join(f"DC={p}" for p in domain_dns.split("."))
        fqdn = socket.getfqdn()
        if "." in fqdn:
            return ",".join(f"DC={p}" for p in fqdn.split(".")[1:])
        return None

    @staticmethod
    def _escape_ldap_filter(value: str) -> str:
        result = value
        for char, escaped in LDAP_ESCAPE_MAP.items():
            result = result.replace(char, escaped)
        return result

    @staticmethod
    def _extract_fio_from_entry(entry) -> Optional[str]:
        for attr in ("name", "cn", "displayName"):
            if hasattr(entry, attr) and getattr(entry, attr):
                return str(getattr(entry, attr).value)
        if hasattr(entry, "givenName") and hasattr(entry, "sn"):
            gn = str(entry.givenName.value) if entry.givenName else ""
            sn = str(entry.sn.value) if entry.sn else ""
            fio = f"{gn} {sn}".strip()
            return fio or None
        return None

    def _search_user_in_ad(self, conn: Connection, account_name: str) -> Optional[str]:
        if not LDAP3_AVAILABLE:
            return None
        search_base = self._get_search_base(conn)
        if not search_base:
            self.logger.error("Cannot determine search_base")
            return None
        escaped = self._escape_ldap_filter(account_name)
        search_filter = f"(&(objectClass=user)(sAMAccountName={escaped}))"
        try:
            conn.search(search_base, search_filter, attributes=LDAP_ATTRIBUTES, size_limit=1)
            if conn.result and conn.result.get("result") != 0:
                desc = conn.result.get("description", "")
                msg = conn.result.get("message", "")
                if "operationsError" in desc or "successful bind must be completed" in msg:
                    self._ad_available = False
                    return None
        except Exception as exc:
            self.logger.error(f"LDAP search error: {exc}", exc_info=True)
            self._ad_available = False
            return None
        if not conn.entries:
            return None
        return self._extract_fio_from_entry(conn.entries[0])
