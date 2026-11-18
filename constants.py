# -*- coding: utf-8 -*-
"""WGFileManager constants: the names other files import
(from ..constants import NAME).

[2026-11-12] the old tables that nothing read any more (UI colours and fonts,
hotkeys, subtitle and player defaults, languages, database and logging
settings ...) were removed; only what is imported somewhere is left.
"""

BOOKMARKS_FILE = "/etc/enigma2/wglocalplayer_bookmarks.json"
CACHE_FILE = "/tmp/wglocalplayer_cache.json"
MAX_CACHE_SIZE = 500
REMOTE_CONNECTIONS_FILE = "/etc/enigma2/wglocalplayer_remote_connections.json"
TRASH_PATH = "/media/hdd/wglocalplayer_trash/"   # the old single trash (core/trash.py OLD_TRASH)

ARCHIVE_EXTENSIONS = ['.zip', '.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz', '.gz', '.bz2', '.xz', '.rar', '.7z']
AUDIO_EXTENSIONS = ['.mp3', '.flac', '.wav', '.aac', '.ogg', '.m4a', '.wma', '.opus', '.ac3', '.dts', '.ape', '.aiff', '.amr']
DEFAULT_FTP_PORT = 21
DEFAULT_SFTP_PORT = 22
DEFAULT_TIMEOUT = 30
ICON_ARCHIVE = "[ARC]"
ICON_AUDIO = "[AUD]"
ICON_BINARY = "[BIN]"
ICON_FOLDER = "[DIR]"
ICON_IMAGE = "[IMG]"
ICON_TEXT = "[TXT]"
ICON_VIDEO = "[VID]"
IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tif', '.tiff', '.svg', '.ico']
TEXT_EXTENSIONS = ['.txt', '.log', '.cfg', '.conf', '.ini', '.xml', '.json', '.py', '.sh', '.csv', '.md', '.nfo', '.srt', '.sub', '.ssa', '.ass', '.vtt']
VIDEO_EXTENSIONS = ['.mp4', '.mkv', '.avi', '.ts', '.m2ts', '.mts', '.mov', '.wmv', '.flv', '.webm', '.mpg', '.mpeg', '.vob', '.divx', '.asf', '.3gp', '.ogv', '.m4v']
