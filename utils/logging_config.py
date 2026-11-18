import logging
import logging.handlers
import os
import queue as _queue
from datetime import datetime

# [2026-11-18] the file write runs on a background thread (QueueListener), so logging
# never blocks the caller -- a slow flash write was able to stall the UI thread (e.g.
# the embedded player during a seek), as seen in WG Media Player.
_LOG_QUEUE = None
_LOG_LISTENER = None

# Default log file path
DEFAULT_LOG_FILE = "/tmp/wglocalplayer.log"
DEFAULT_LOG_LEVEL = logging.WARNING
MAX_LOG_SIZE = 1024 * 1024  # [2026-11-12] 1 MB (it lives in /tmp: the box's memory; was 10 MB x 6)
BACKUP_COUNT = 1

class _ReopeningFileHandler(logging.handlers.RotatingFileHandler):
    """[2026-11-12] a RotatingFileHandler that starts the file again when
    something else deletes it (on the box /tmp/wglocalplayer.log vanished while
    Enigma2 kept writing into the deleted copy, so nobody could read it)"""

    def emit(self, record):
        try:
            if self.stream is not None and not os.path.exists(self.baseFilename):
                self.stream.close()
                self.stream = None          # the next write opens a new file
        except Exception:
            pass
        logging.handlers.RotatingFileHandler.emit(self, record)


def setup_logging():
    """Set up logging for WGLocalPlayer.

    Writes to /tmp/wglocalplayer.log (with rotation) and mirrors
    warnings+ to the console. Handlers attach ONLY to this plugin's
    "WGLocalPlayer" logger - the old version hijacked the root logger,
    which would have redirected the whole system's logging.

    round-7 fix pack: max_size / backup_count / level were undefined
    names (NameError) so no log file was ever created; the dead code
    after the first return is also removed.
    """
    log_file = "/tmp/wglocalplayer.log"

    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    logger = logging.getLogger("WGLocalPlayer")
    # [2026-11-12] what happened and errors; every step (DEBUG) only with
    # Setup > Detailed log (set_detailed)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Clear only OUR handlers so re-calls don't duplicate lines
    for h in list(logger.handlers):
        logger.removeHandler(h)

    # Console handler: warnings and worse only (keeps the box quiet)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.WARNING)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler: everything, with rotation. If it can't be created,
    # keep going console-only instead of crashing the plugin.
    try:
        file_handler = _ReopeningFileHandler(
            log_file,
            maxBytes=MAX_LOG_SIZE,
            backupCount=BACKUP_COUNT,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        # [2026-11-18] file writes go through a background thread so a slow flash write
        # never blocks the caller (the UI thread). Falls back to a direct handler.
        try:
            global _LOG_QUEUE, _LOG_LISTENER
            if _LOG_LISTENER is not None:
                try:
                    _LOG_LISTENER.stop()
                except Exception:
                    pass
            _LOG_QUEUE = _queue.Queue(-1)
            qh = logging.handlers.QueueHandler(_LOG_QUEUE)
            qh.setLevel(logging.DEBUG)
            logger.addHandler(qh)
            _LOG_LISTENER = logging.handlers.QueueListener(
                _LOG_QUEUE, file_handler, respect_handler_level=True)
            _LOG_LISTENER.start()
        except Exception:
            logger.addHandler(file_handler)     # fallback: write directly
    except Exception as e:
        print("[WGLocalPlayer] could not create %s: %s" % (log_file, e))
    # [2026-11-11] in Enigma2's own log too, so a missing file can be traced
    print("[WGLocalPlayer] logging to %s (handlers: %d)" % (log_file, len(logger.handlers)))

    logger.info("WGLocalPlayer logging initialised -> %s", log_file)
    return logger

def set_detailed(on):
    """Setup > Detailed log: every step (for a problem report) or only what happened"""
    logging.getLogger("WGLocalPlayer").setLevel(logging.DEBUG if on else logging.INFO)


def get_logger(name):
    """Get a logger instance with proper naming"""
    # Extract module name
    if name.startswith('Plugins.Extensions.WGLocalPlayer.'):
        name = name.replace('Plugins.Extensions.WGLocalPlayer.', '')
    
    # Special handling for subtitle modules
    if 'subtitle' in name.lower():
        return logging.getLogger(f'WGLocalPlayer.Subtitle.{name}')
    
    return logging.getLogger(f'WGLocalPlayer.{name}')
