"""."""

import asyncio
from dataclasses import dataclass
import logging

from homeassistant.core import HomeAssistant
from homeassistant.helpers import storage

from .config_entry import ConfigData, New_NameConfigEntry, convertToConfigData
from .const import DOMAIN
from .tcl import (
    CloudUrlsResponse,
    DoAccountAuthResponse,
    GetAwsCredentialsResponse,
    RefreshTokensResponse,
    check_if_expired,
    check_if_jwt_expired,
    do_account_auth,
    get_aws_credentials,
    get_cloud_urls,
    refreshTokens,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class StorageData:
    authData: DoAccountAuthResponse | None = None
    cloudUrlsData: CloudUrlsResponse | None = None
    refreshTokensData: RefreshTokensResponse | None = None
    awsCredentialsData: GetAwsCredentialsResponse | None = None


class SessionManager:
    def __init__(
        self,
        hass: HomeAssistant,
        configData: ConfigData | None = None,
        config_entry: New_NameConfigEntry | None = None,
        in_memory: bool = False,
    ) -> None:
        if configData is not None:
            self.configData = configData
        else:
            self.configData = convertToConfigData(config_entry)
        self.hass = hass
        entry_id = getattr(config_entry, "entry_id", None) if config_entry is not None else None
        if entry_id:
            store_key = f"{DOMAIN}.session.{entry_id}"
        elif self.configData.username:
            store_key = f"{DOMAIN}.session.{self.configData.username}"
        else:
            store_key = DOMAIN
        self._store: storage.Store[dict] | None = (
            None
            if in_memory
            else storage.Store(hass=hass, version=1, key=store_key)
        )
        self._auth_lock = asyncio.Lock()
        self._refresh_lock = asyncio.Lock()
        self._aws_credentials_lock = asyncio.Lock()
        self._cloud_urls_lock = asyncio.Lock()
        self.storageData = StorageData(
            authData=None,
            refreshTokensData=None,
            awsCredentialsData=None,
            cloudUrlsData=None,
        )

    def is_verbose_device_logging(self) -> bool:
        return self.configData.verbose_device_logging

    def is_verbose_session_logging(self) -> bool:
        return self.configData.verbose_session_logging

    def is_verbose_setup_logging(self) -> bool:
        return self.configData.verbose_setup_logging

    def get_config_data(self) -> ConfigData:
        return self.configData

    async def get_aws_region(self) -> str:
        cloud_urls = await self.async_aws_cloud_urls()
        return cloud_urls.data.cloud_region

    async def _async_save_storage(self) -> None:
        if self._store is not None:
            await self._store.async_save(data=self.storageData)

    async def async_load(self) -> StorageData:
        """Load the stored data."""
        storageData = StorageData(
            authData=None,
            refreshTokensData=None,
            awsCredentialsData=None,
            cloudUrlsData=None,
        )
        data = await self._store.async_load() if self._store is not None else None
        if data is None:
            if self.is_verbose_session_logging():
                _LOGGER.info(
                    "SessionManager.async_load: No data found, creating new StorageData"
                )
        else:
            if self.is_verbose_session_logging():
                _LOGGER.info("SessionManager.async_load: Data found, load StorageData")
            if data.get("authData") is not None:
                storageData.authData = DoAccountAuthResponse(data["authData"])
            else:
                if self.is_verbose_session_logging():
                    _LOGGER.info("SessionManager.async_load authData is None")

            if data.get("refreshTokensData") is not None:
                storageData.refreshTokensData = RefreshTokensResponse(
                    data["refreshTokensData"]
                )
            else:
                if self.is_verbose_session_logging():
                    _LOGGER.info("SessionManager.async_load refreshTokensData is None")

            if data.get("awsCredentialsData") is not None:
                storageData.awsCredentialsData = GetAwsCredentialsResponse(
                    data["awsCredentialsData"]
                )
            else:
                if self.is_verbose_session_logging():
                    _LOGGER.info("SessionManager.async_load awsCredentialsData is None")

            if data.get("cloudUrlsData") is not None:
                storageData.cloudUrlsData = CloudUrlsResponse(data["cloudUrlsData"])
            else:
                if self.is_verbose_session_logging():
                    _LOGGER.info("SessionManager.async_load cloudUrlsData is None")

        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.async_load done")
        self.storageData = storageData
        return storageData

    async def clear_storage(self) -> None:
        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.clear_storage")
        self.storageData.refreshTokensData = None
        self.storageData.authData = None
        self.storageData.awsCredentialsData = None
        self.storageData.cloudUrlsData = None
        await self._async_save_storage()
        await self.async_load()

    async def _async_force_get_auth_data_unlocked(
        self, allowInvalid: bool = False
    ) -> DoAccountAuthResponse:
        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.async_force_get_auth_data")
        authData = await do_account_auth(
            hass=self.hass,
            username=self.configData.username,
            password=self.configData.password,
            login_url=self.configData.app_login_url,
            verbose_logging=self.is_verbose_session_logging(),
        )

        self.storageData.authData = authData
        await self._async_save_storage()
        if authData is None and not allowInvalid:
            raise ValueError(
                "SessionManager.async_force_get_auth_data: authData is None"
            )
        return authData

    async def async_force_get_auth_data(
        self, allowInvalid: bool = False
    ) -> DoAccountAuthResponse:
        async with self._auth_lock:
            return await self._async_force_get_auth_data_unlocked(allowInvalid)

    async def async_get_auth_data(
        self, allowInvalid: bool = False
    ) -> DoAccountAuthResponse:
        async with self._auth_lock:
            if self.storageData.authData is not None:
                if self.is_verbose_session_logging():
                    _LOGGER.debug(
                        "SessionManager.async_get_auth_data.resolve from storage"
                    )
                if check_if_jwt_expired(
                    "authData.token", self.storageData.authData.token, "exp"
                ):
                    if self.is_verbose_session_logging():
                        _LOGGER.debug("SessionManager.async_get_auth_data token expired")
                    return await self._async_force_get_auth_data_unlocked(allowInvalid)

                if check_if_jwt_expired(
                    "authData.refresh_token",
                    self.storageData.authData.refresh_token,
                    "exp",
                ):
                    if self.is_verbose_session_logging():
                        _LOGGER.debug(
                            "SessionManager.async_get_auth_data refresh_token expired"
                        )
                    return await self._async_force_get_auth_data_unlocked(allowInvalid)
                return self.storageData.authData

            return await self._async_force_get_auth_data_unlocked(allowInvalid)

    async def _async_force_refresh_tokens_unlocked(self) -> RefreshTokensResponse:
        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.async_force_refresh_tokens")
        authData = await self.async_get_auth_data()
        cloud_urls = await self.async_aws_cloud_urls()

        refreshTokensData = await refreshTokens(
            hass=self.hass,
            refresh_tokens_url=cloud_urls.data.cloud_url,
            username=authData.user.username,
            accessToken=authData.token,
            appId=self.configData.app_id,
            verbose_logging=self.is_verbose_session_logging(),
        )

        self.storageData.refreshTokensData = refreshTokensData
        await self._async_save_storage()
        if refreshTokensData is None:
            raise ValueError(
                "SessionManager.async_force_refresh_tokens: refreshTokensData is None"
            )
        return refreshTokensData

    async def async_force_refresh_tokens(self) -> RefreshTokensResponse:
        async with self._refresh_lock:
            return await self._async_force_refresh_tokens_unlocked()

    async def async_refresh_tokens(self) -> RefreshTokensResponse:
        async with self._refresh_lock:
            if self.storageData.refreshTokensData is not None:
                if self.is_verbose_session_logging():
                    _LOGGER.debug(
                        "SessionManager.async_refresh_tokens.resolve from storage"
                    )

                if check_if_jwt_expired(
                    "saas_token",
                    self.storageData.refreshTokensData.data.saas_token,
                    "expiredDate",
                ):
                    if self.is_verbose_session_logging():
                        _LOGGER.debug(
                            "SessionManager.async_refresh_tokens saas_token expired"
                        )
                    return await self._async_force_refresh_tokens_unlocked()

                if check_if_jwt_expired(
                    "cognito_token",
                    self.storageData.refreshTokensData.data.cognito_token,
                    "exp",
                ):
                    if self.is_verbose_session_logging():
                        _LOGGER.debug(
                            "SessionManager.async_refresh_tokens cognito_token expired"
                        )
                    return await self._async_force_refresh_tokens_unlocked()

                return self.storageData.refreshTokensData

            return await self._async_force_refresh_tokens_unlocked()

    async def _async_force_aws_credentials_unlocked(self) -> GetAwsCredentialsResponse:
        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.async_force_aws_credentials")
        refreshTokensData = await self.async_refresh_tokens()
        aws_region = await self.get_aws_region()

        awsCredentials = await get_aws_credentials(
            hass=self.hass,
            aws_region=aws_region,
            cognitoToken=refreshTokensData.data.cognito_token,
            verbose_logging=self.is_verbose_session_logging(),
        )

        self.storageData.awsCredentialsData = awsCredentials
        await self._async_save_storage()
        if awsCredentials is None:
            raise ValueError(
                "SessionManager.async_force_aws_credentials: awsCredentials is None"
            )
        return awsCredentials

    async def async_force_aws_credentials(self) -> GetAwsCredentialsResponse:
        async with self._aws_credentials_lock:
            return await self._async_force_aws_credentials_unlocked()

    async def async_aws_credentials(self) -> GetAwsCredentialsResponse:
        async with self._aws_credentials_lock:
            if self.storageData.awsCredentialsData is not None:
                if self.is_verbose_session_logging():
                    _LOGGER.debug(
                        "SessionManager.async_aws_credentials.resolve from storage"
                    )

                if check_if_expired(
                    self.storageData.awsCredentialsData.Credentials.expiration
                ):
                    if self.is_verbose_session_logging():
                        _LOGGER.info(
                            "SessionManager.async_aws_credentials Credentials expired"
                        )
                    return await self._async_force_aws_credentials_unlocked()

                return self.storageData.awsCredentialsData

            return await self._async_force_aws_credentials_unlocked()

    async def _async_force_cloud_urls_unlocked(self) -> CloudUrlsResponse:
        if self.is_verbose_session_logging():
            _LOGGER.info("SessionManager.async_force_cloud_urls")
        authData = await self.async_get_auth_data()

        cloudUrls = await get_cloud_urls(
            hass=self.hass,
            cloud_urls=self.configData.cloud_urls,
            username=authData.user.username,
            token=authData.token,
            verbose_logging=self.is_verbose_session_logging(),
        )

        self.storageData.cloudUrlsData = cloudUrls
        await self._async_save_storage()
        if cloudUrls is None:
            raise ValueError(
                "SessionManager.async_force_cloud_urls: awsCredentials is None"
            )
        return cloudUrls

    async def async_force_cloud_urls(self) -> CloudUrlsResponse:
        async with self._cloud_urls_lock:
            return await self._async_force_cloud_urls_unlocked()

    async def async_aws_cloud_urls(self) -> CloudUrlsResponse:
        async with self._cloud_urls_lock:
            if self.storageData.cloudUrlsData is not None:
                if self.is_verbose_session_logging():
                    _LOGGER.debug(
                        "SessionManager.async_aws_cloud_urls.resolve from storage"
                    )
                return self.storageData.cloudUrlsData

            return await self._async_force_cloud_urls_unlocked()
