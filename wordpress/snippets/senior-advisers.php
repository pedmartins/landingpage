/**
 * Senior Advisers — AI Governance Network
 *
 * Colar no plugin Code Snippets (PHP, correr em todo o lado).
 * Não incluir a tag <?php: o plugin já trata o snippet como PHP.
 *
 * Cria o papel senior_adviser, campos de perfil e a rota pública
 * GET /wp-json/aigov/v1/senior-advisers.
 */

if (!defined('ABSPATH')) {
    exit;
}

add_action('init', function () {
    if (!get_role('senior_adviser')) {
        add_role('senior_adviser', 'Senior Adviser', array('read' => true));
    }
});

/**
 * O ecrã de utilizador do WordPress só guarda um papel. Esta caixa
 * acrescenta ou tira senior_adviser sem mexer no papel escolhido
 * na lista (Editor, Autor, etc.).
 */
function aigov_user_can_edit_profile($user_id) {
    return current_user_can('edit_user', $user_id);
}

function aigov_profile_fields($user) {
    if (!($user instanceof WP_User) || !aigov_user_can_edit_profile($user->ID)) {
        return;
    }
    $photo = (string) get_user_meta($user->ID, 'aigov_photo_id', true);
    $can_promote = current_user_can('promote_user', $user->ID);
    $is_adviser = in_array('senior_adviser', (array) $user->roles, true);
    ?>
    <h2>Senior Adviser</h2>
    <p>Estes dados aparecem no perfil público da AI Governance Network. O slug entra no URL e deve manter-se estável.</p>
    <?php wp_nonce_field('aigov_save_adviser_profile', 'aigov_profile_nonce'); ?>
    <table class="form-table" role="presentation">
        <?php if ($can_promote) : ?>
        <tr>
            <th scope="row">Papel adicional</th>
            <td>
                <input type="hidden" name="aigov_role_present" value="1">
                <label for="aigov_is_senior_adviser">
                    <input type="checkbox" name="aigov_is_senior_adviser" id="aigov_is_senior_adviser" value="1" <?php checked($is_adviser); ?>>
                    Senior Adviser
                </label>
                <p class="description">Acrescenta o papel <code>senior_adviser</code> ao papel principal. Não substitui Editor, Autor ou outro papel já atribuído.</p>
            </td>
        </tr>
        <?php endif; ?>
        <tr>
            <th scope="row"><label for="aigov_photo_id">Fotografia</label></th>
            <td>
                <input type="text" class="regular-text" name="aigov_photo_id" id="aigov_photo_id" value="<?php echo esc_attr($photo); ?>">
                <button type="button" class="button" id="aigov_photo_pick">Escolher da biblioteca</button>
                <p class="description">ID do anexo na biblioteca multimédia, ou um URL https da fotografia.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_headline_pt">Título (pt-PT)</label></th>
            <td><input type="text" class="regular-text" name="aigov_headline_pt" id="aigov_headline_pt" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_headline_pt', true)); ?>"></td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_headline_en">Título (EN)</label></th>
            <td><input type="text" class="regular-text" name="aigov_headline_en" id="aigov_headline_en" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_headline_en', true)); ?>"></td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_bio_pt">Biografia (pt-PT)</label></th>
            <td><textarea class="large-text" rows="5" name="aigov_bio_pt" id="aigov_bio_pt"><?php echo esc_textarea((string) get_user_meta($user->ID, 'aigov_bio_pt', true)); ?></textarea></td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_bio_en">Biografia (EN)</label></th>
            <td><textarea class="large-text" rows="5" name="aigov_bio_en" id="aigov_bio_en"><?php echo esc_textarea((string) get_user_meta($user->ID, 'aigov_bio_en', true)); ?></textarea></td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_linkedin">LinkedIn</label></th>
            <td><input type="url" class="regular-text" name="aigov_linkedin" id="aigov_linkedin" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_linkedin', true)); ?>" placeholder="https://www.linkedin.com/in/…"></td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_booking_url">Marcação (Zoho Bookings)</label></th>
            <td>
                <input type="url" class="regular-text" name="aigov_booking_url" id="aigov_booking_url" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_booking_url', true)); ?>">
                <p class="description">URL da página ou do embed do Zoho Bookings deste consultor.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_public_slug">Slug público</label></th>
            <td>
                <input type="text" class="regular-text" name="aigov_public_slug" id="aigov_public_slug" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_public_slug', true)); ?>" pattern="[a-z0-9]+(?:-[a-z0-9]+)*">
                <p class="description">Fica no URL (<code>/consultores/slug</code>). Para o Pedro Martins use <code>pedro-martins</code>. Se gravar o campo vazio, o slug anterior mantém-se.</p>
            </td>
        </tr>
        <tr>
            <th scope="row">Destaque</th>
            <td>
                <label for="aigov_featured">
                    <input type="checkbox" name="aigov_featured" id="aigov_featured" value="1" <?php checked(get_user_meta($user->ID, 'aigov_featured', true), '1'); ?>>
                    Mostrar este perfil no logótipo do site
                </label>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_order">Ordem</label></th>
            <td>
                <input type="number" class="small-text" name="aigov_order" id="aigov_order" step="1" value="<?php echo esc_attr((string) (int) get_user_meta($user->ID, 'aigov_order', true)); ?>">
                <p class="description">Número inteiro. A lista ordena por este valor e, em empate, pelo nome.</p>
            </td>
        </tr>
    </table>
    <?php
}

add_action('show_user_profile', 'aigov_profile_fields');
add_action('edit_user_profile', 'aigov_profile_fields');

function aigov_save_profile($user_id) {
    if (!isset($_POST['aigov_profile_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['aigov_profile_nonce'])), 'aigov_save_adviser_profile')) {
        return;
    }
    if (!aigov_user_can_edit_profile($user_id)) {
        return;
    }

    $photo = isset($_POST['aigov_photo_id']) ? trim((string) wp_unslash($_POST['aigov_photo_id'])) : '';
    if ($photo === '') {
        delete_user_meta($user_id, 'aigov_photo_id');
    } elseif (ctype_digit($photo)) {
        update_user_meta($user_id, 'aigov_photo_id', (string) absint($photo));
    } else {
        $url = esc_url_raw($photo);
        if ($url !== '') {
            update_user_meta($user_id, 'aigov_photo_id', $url);
        }
    }

    foreach (array('aigov_headline_pt' => 'aigov_headline_pt', 'aigov_headline_en' => 'aigov_headline_en') as $field => $meta) {
        $value = isset($_POST[$field]) ? sanitize_text_field(wp_unslash($_POST[$field])) : '';
        update_user_meta($user_id, $meta, $value);
    }
    foreach (array('aigov_bio_pt', 'aigov_bio_en') as $field) {
        $value = isset($_POST[$field]) ? wp_kses_post(wp_unslash($_POST[$field])) : '';
        update_user_meta($user_id, $field, $value);
    }
    foreach (array('aigov_linkedin', 'aigov_booking_url') as $field) {
        $value = isset($_POST[$field]) ? esc_url_raw(wp_unslash($_POST[$field])) : '';
        update_user_meta($user_id, $field, $value);
    }

    $slug = isset($_POST['aigov_public_slug']) ? sanitize_title(wp_unslash($_POST['aigov_public_slug'])) : '';
    if ($slug !== '') {
        update_user_meta($user_id, 'aigov_public_slug', $slug);
    }

    if (!empty($_POST['aigov_featured'])) {
        update_user_meta($user_id, 'aigov_featured', '1');
    } else {
        update_user_meta($user_id, 'aigov_featured', '');
    }

    $order = isset($_POST['aigov_order']) ? (int) $_POST['aigov_order'] : 0;
    if ($order < 0) {
        $order = 0;
    }
    update_user_meta($user_id, 'aigov_order', $order);

    aigov_sync_senior_adviser_role($user_id);
}

add_action('personal_options_update', 'aigov_save_profile');
add_action('edit_user_profile_update', 'aigov_save_profile');

/**
 * edit_user() grava o papel da lista depois deste hook e apaga papéis
 * extra. Volta a aplicar a caixa quando o WordPress chama set_role.
 */
function aigov_sync_senior_adviser_role($user_id) {
    if (empty($_POST['aigov_role_present'])) {
        return;
    }
    if (!isset($_POST['aigov_profile_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['aigov_profile_nonce'])), 'aigov_save_adviser_profile')) {
        return;
    }
    if (!current_user_can('promote_user', $user_id)) {
        return;
    }
    $dropdown = isset($_POST['role']) ? sanitize_key(wp_unslash($_POST['role'])) : '';
    $want = !empty($_POST['aigov_is_senior_adviser']) || $dropdown === 'senior_adviser';
    clean_user_cache($user_id);
    $user = get_userdata($user_id);
    if (!$user) {
        return;
    }
    $has = in_array('senior_adviser', (array) $user->roles, true);
    if ($want && !$has) {
        $user->add_role('senior_adviser');
    } elseif (!$want && $has) {
        $user->remove_role('senior_adviser');
    }
}

add_action('set_user_role', 'aigov_sync_senior_adviser_role');

add_action('admin_enqueue_scripts', function ($hook) {
    if ($hook === 'profile.php' || $hook === 'user-edit.php') {
        wp_enqueue_media();
    }
});

add_action('admin_footer-profile.php', 'aigov_photo_picker_script');
add_action('admin_footer-user-edit.php', 'aigov_photo_picker_script');

function aigov_photo_picker_script() {
    ?>
    <script>
    (function () {
      var button = document.getElementById('aigov_photo_pick');
      var input = document.getElementById('aigov_photo_id');
      if (!button || !input || !window.wp || !wp.media) return;
      button.addEventListener('click', function (event) {
        event.preventDefault();
        var frame = wp.media({
          title: 'Fotografia do consultor',
          button: { text: 'Usar esta fotografia' },
          multiple: false,
          library: { type: 'image' }
        });
        frame.on('select', function () {
          var attachment = frame.state().get('selection').first().toJSON();
          if (attachment && attachment.id) input.value = String(attachment.id);
        });
        frame.open();
      });
    })();
    </script>
    <?php
}

function aigov_public_photo($raw) {
    $raw = is_string($raw) ? trim($raw) : '';
    if ($raw !== '' && ctype_digit($raw)) {
        $id = (int) $raw;
        $full = wp_get_attachment_image_url($id, 'full');
        if (!$full) {
            return null;
        }
        $medium = wp_get_attachment_image_url($id, 'medium');
        return array(
            'full' => esc_url_raw($full),
            'medium' => esc_url_raw($medium ? $medium : $full),
        );
    }
    $url = esc_url_raw($raw);
    if ($url === '') {
        return null;
    }
    return array('full' => $url, 'medium' => $url);
}

function aigov_rest_senior_advisers() {
    $users = get_users(array(
        'role' => 'senior_adviser',
        'orderby' => 'display_name',
        'order' => 'ASC',
        'fields' => 'all',
    ));
    $rows = array();
    foreach ($users as $user) {
        if (!in_array('senior_adviser', (array) $user->roles, true)) {
            continue;
        }
        $slug = sanitize_title((string) get_user_meta($user->ID, 'aigov_public_slug', true));
        if ($slug === '') {
            $slug = sanitize_title($user->display_name);
        }
        if ($slug === '') {
            continue;
        }
        $name = sanitize_text_field($user->display_name);
        if ($name === '') {
            continue;
        }
        $rows[] = array(
            'id' => (int) $user->ID,
            'slug' => $slug,
            'name' => $name,
            'headline_pt' => sanitize_text_field((string) get_user_meta($user->ID, 'aigov_headline_pt', true)),
            'headline_en' => sanitize_text_field((string) get_user_meta($user->ID, 'aigov_headline_en', true)),
            'bio_pt' => wp_kses_post((string) get_user_meta($user->ID, 'aigov_bio_pt', true)),
            'bio_en' => wp_kses_post((string) get_user_meta($user->ID, 'aigov_bio_en', true)),
            'photo' => aigov_public_photo((string) get_user_meta($user->ID, 'aigov_photo_id', true)),
            'linkedin' => esc_url_raw((string) get_user_meta($user->ID, 'aigov_linkedin', true)),
            'booking_url' => esc_url_raw((string) get_user_meta($user->ID, 'aigov_booking_url', true)),
            'featured' => get_user_meta($user->ID, 'aigov_featured', true) === '1',
            'order' => (int) get_user_meta($user->ID, 'aigov_order', true),
        );
    }
    usort($rows, function ($a, $b) {
        if ($a['order'] !== $b['order']) {
            return $a['order'] <=> $b['order'];
        }
        return strcasecmp($a['name'], $b['name']);
    });
    $response = rest_ensure_response($rows);
    $response->header('Cache-Control', 'public, max-age=300');
    return $response;
}

add_action('rest_api_init', function () {
    register_rest_route('aigov/v1', '/senior-advisers', array(
        'methods' => 'GET',
        'callback' => 'aigov_rest_senior_advisers',
        'permission_callback' => '__return_true',
    ));
});
