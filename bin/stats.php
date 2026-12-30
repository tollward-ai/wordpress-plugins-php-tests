<?php /* must-use plugin for leftovers.py: what a front page costs */
if (getenv('WPT_STATS')) add_action('shutdown', static function () {
    $src = static function ($d) { $o = []; foreach ($d->done as $h) { $s = $d->registered[$h]->src ?? ''; if (is_string($s) && str_contains($s, '/plugins/')) $o[] = strtok(substr($s, strpos($s, '/plugins/') + 9), '?'); } return array_values(array_unique($o)); };
    file_put_contents(getenv('WPT_STATS'), json_encode(['queries' => get_num_queries(), 'memory' => memory_get_peak_usage(), 'js' => $src(wp_scripts()), 'css' => $src(wp_styles())]));
}, PHP_INT_MAX);
