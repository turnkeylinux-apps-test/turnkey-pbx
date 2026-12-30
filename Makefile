# FreePBX 17 does not suit PHP 8.4 of Debian 13: packages of deb.sury.org
PHP_VERSION = 8.3

PHP_MEMORY_LIMIT = 256M
PHP_UPLOAD_MAX_FILESIZE = 50M
PHP_POST_MAX_SIZE = 55M
PHP_MAX_EXECUTION_TIME = 120

include $(FAB_PATH)/common/mk/turnkey/lamp.mk

# after lamp.mk, which sets its own list
WEBMIN_FW_TCP_INCOMING += 5060 5061 8003 8089
WEBMIN_FW_UDP_INCOMING = 5060 10000:20000

include $(FAB_PATH)/common/mk/turnkey.mk
