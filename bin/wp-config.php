<?php
define('DB_NAME', getenv('WPT_DB')); define('DB_USER', 'root'); define('DB_PASSWORD', ''); define('DB_HOST', '127.0.0.1:33921');
define('DB_CHARSET', 'utf8mb4'); define('DB_COLLATE', '');
foreach (['AUTH_KEY','SECURE_AUTH_KEY','LOGGED_IN_KEY','NONCE_KEY','AUTH_SALT','SECURE_AUTH_SALT','LOGGED_IN_SALT','NONCE_SALT'] as $k) define($k, 'test-bench-'.$k);
$table_prefix = 'wp_';
define('WP_HOME', 'http://wptest.local'); define('WP_SITEURL', 'http://wptest.local');
define('WP_CONTENT_DIR', getenv('WPT_CONTENT')); define('WP_CONTENT_URL', 'http://wptest.local/wp-content');
define('WP_DEBUG', true); define('WP_DEBUG_DISPLAY', false); define('WP_DEBUG_LOG', getenv('WPT_LOG'));
define('DISABLE_WP_CRON', true); define('AUTOMATIC_UPDATER_DISABLED', true); define('WP_MEMORY_LIMIT', '512M');
if (!defined('ABSPATH')) define('ABSPATH', __DIR__.'/');
require_once ABSPATH.'wp-settings.php';
