<?php
/* Test helper, loaded as a must-use plugin. Signs in user 1 when asked, blocks network and mail, lists admin pages. */
if (getenv('WPT_USER')) {
    add_filter('determine_current_user', static fn () => 1, 9999);
    function auth_redirect() {}
}
add_filter('pre_http_request', static fn () => new WP_Error('http_request_failed', 'No network in the test bench'), PHP_INT_MAX);
add_filter('pre_wp_mail', '__return_true', PHP_INT_MAX);
add_filter('doing_it_wrong_trigger_error', '__return_false', PHP_INT_MAX);
foreach (['function', 'constructor', 'class', 'file', 'argument', 'hook'] as $k) add_filter("deprecated_{$k}_trigger_error", '__return_false', PHP_INT_MAX);
if (getenv('WPT_MENU')) add_action('admin_menu', static function () {
    global $menu, $submenu; $all = [];
    foreach ((array) $menu as $m) $all[] = $m[2] ?? '';
    foreach ((array) $submenu as $rows) foreach ((array) $rows as $m) $all[] = $m[2] ?? '';
    file_put_contents(getenv('WPT_MENU'), json_encode(array_values(array_unique(array_filter($all, 'is_string')))));
}, PHP_INT_MAX);
