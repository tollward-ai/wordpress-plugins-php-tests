<?php /* activate or deactivate, the way wp-admin does it */
define('WP_ADMIN', true); require __DIR__.'/wp-load.php'; require_once ABSPATH.'wp-admin/includes/admin.php';
$do = $_GET['do']; $files = array_keys(get_plugins('/'.$_GET['slug']));
$main = null; foreach ($files as $f) { if ($main === null || $f === $_GET['slug'].'.php') $main = $f; }
if ($main === null) { echo 'RESULT:no plugin file'; exit; }
$main = $_GET['slug'].'/'.$main;
if ($do === 'activate') { $r = activate_plugin($main); echo 'RESULT:', is_wp_error($r) ? $r->get_error_code().': '.wp_strip_all_tags($r->get_error_message()) : 'ok'; }
elseif ($do === 'status') echo 'RESULT:', is_plugin_active($main) ? 'ok' : 'not active';
else { deactivate_plugins($main); echo 'RESULT:', is_plugin_active($main) ? 'still active' : 'ok'; }
