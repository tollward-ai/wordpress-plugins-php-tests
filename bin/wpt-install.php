<?php define('WP_INSTALLING', true); require __DIR__.'/wp-load.php'; require ABSPATH.'wp-admin/includes/upgrade.php';
wp_install('Test', 'admin', 'admin@example.com', true, '', 'not-a-real-password'); update_option('permalink_structure', ''); echo "INSTALLED";
