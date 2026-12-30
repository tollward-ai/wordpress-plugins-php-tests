<?php /* delete a plugin the way wp-admin does it: runs its uninstall code, then removes its folder */
define('WP_ADMIN', true); require __DIR__.'/wp-load.php'; require_once ABSPATH.'wp-admin/includes/admin.php';
$slug = $_GET['slug']; $files = array_keys(get_plugins('/'.$slug)); $main = null;
foreach ($files as $f) { if ($main === null || $f === $slug.'.php') $main = $f; }
if ($main === null) { echo 'RESULT:no plugin file'; exit; }
$r = delete_plugins([$slug.'/'.$main]);
echo 'RESULT:', $r === true ? 'ok' : (is_wp_error($r) ? $r->get_error_code().': '.wp_strip_all_tags($r->get_error_message()) : var_export($r, true));
