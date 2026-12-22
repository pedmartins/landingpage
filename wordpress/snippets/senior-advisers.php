/**
 * Senior Advisers — AI Governance Network
 * Versão 4 (2026-12-15).
 *
 * Colar no plugin Code Snippets (PHP, correr em todo o lado).
 * Não incluir a tag <?php: o plugin já trata o snippet como PHP.
 *
 * Versão 1: papel senior_adviser, campos de perfil e
 * GET /wp-json/aigov/v1/senior-advisers.
 *
 * Versão 2 acrescenta:
 * - página pública /consultor/<slug>/ (pt-PT) e /en/consultor/<slug>/ (?lang=en também)
 * - vCard GET /wp-json/aigov/v1/senior-advisers/<slug>/vcard
 * - profile_url e vcard_url na lista JSON
 * - email e telefone de contacto (só no vCard, não na lista nem na página)
 * - QR do cartão digital só com sessão de senior adviser (ou administrador),
 *   pedido pelo browser para o HTML anónimo nunca o incluir
 *
 * Versão 3 acrescenta os 10 artigos mais recentes do consultor (ligados
 * ao site público) e a miniatura quadrada aigov_adviser_square (600×600).
 *
 * Versão 4: meta aigov_author_ids (só quem promove utilizadores) e
 * author_ids na lista JSON. Os artigos passam a sair desses autores.
 * O id do próprio consultor entra sempre.
 *
 * Cache do QR: o HTML público não contém a imagem. Quem tem sessão recebe
 * Cache-Control: private, no-store e um script que pede
 * GET /wp-json/aigov/v1/senior-advisers/<slug>/qr com o nonce wp_rest.
 * Essa rota responde 401 sem sessão e private/no-store com sessão.
 * DONOTCACHEPAGE evita que WP Rocket, LiteSpeed e afins gravem a variante
 * com sessão. Se uma cache ignorar o cookie e servir essa variante, o
 * script continua sem o cookie de login e a rota não devolve o QR.
 */

if (!defined('ABSPATH')) {
    exit;
}

if (!defined('AIGOV_ADVISERS_VERSION')) {
    define('AIGOV_ADVISERS_VERSION', '4');
}

add_action('init', function () {
    if (!get_role('senior_adviser')) {
        add_role('senior_adviser', 'Senior Adviser', array('read' => true));
    }
});

add_action('after_setup_theme', function () {
    // Adviser photos square 1:1 600x600 hard crop; circle drawn by the landing with bg #0B3D5C.
    add_image_size('aigov_adviser_square', 600, 600, true);
});

/**
 * O ecrã de utilizador do WordPress só guarda um papel. Esta caixa
 * acrescenta ou tira senior_adviser sem mexer no papel escolhido
 * na lista (Editor, Autor, etc.).
 */
function aigov_user_can_edit_profile($user_id) {
    return current_user_can('edit_user', $user_id);
}

function aigov_user_can_promote() {
    return current_user_can('promote_users');
}

function aigov_user_slug($user) {
    $slug = sanitize_title((string) get_user_meta($user->ID, 'aigov_public_slug', true));
    if ($slug === '') {
        $slug = sanitize_title($user->display_name);
    }
    return $slug;
}

function aigov_profile_url($slug, $lang = 'pt') {
    $slug = sanitize_title($slug);
    if ($slug === '') {
        return '';
    }
    if ($lang === 'en') {
        return home_url('/en/consultor/' . $slug . '/');
    }
    return home_url('/consultor/' . $slug . '/');
}

function aigov_vcard_url($slug) {
    $slug = sanitize_title($slug);
    if ($slug === '') {
        return '';
    }
    return rest_url('aigov/v1/senior-advisers/' . $slug . '/vcard');
}

function aigov_booking_url($slug, $lang = 'pt') {
    $slug = sanitize_title($slug);
    $base = $lang === 'en'
        ? 'https://www.ai-gov.network/en/book'
        : 'https://www.ai-gov.network/book';
    return $base . '?consultor=' . rawurlencode($slug);
}

function aigov_qr_asset_url($slug, $kind) {
    $slug = sanitize_title($slug);
    $ext = $kind === 'png' ? 'png' : 'svg';
    return 'https://www.ai-gov.network/consultores/' . rawurlencode($slug) . '/qr.' . $ext;
}

function aigov_profile_fields($user) {
    if (!($user instanceof WP_User) || !aigov_user_can_edit_profile($user->ID)) {
        return;
    }
    $photo = (string) get_user_meta($user->ID, 'aigov_photo_id', true);
    $can_promote = aigov_user_can_promote();
    $is_adviser = in_array('senior_adviser', (array) $user->roles, true);
    $slug = aigov_user_slug($user);
    $profile = ($is_adviser && $slug !== '') ? aigov_profile_url($slug) : '';
    $mine = (int) get_current_user_id() === (int) $user->ID;
    ?>
    <h2>Senior Adviser</h2>
    <p>Estes dados alimentam a página pública do consultor na plataforma (<code>/consultor/slug/</code>) e o perfil no site AI-GOV. O slug entra no URL e deve manter-se estável.</p>
    <?php if ($profile !== '') : ?>
    <p>
        <a href="<?php echo esc_url($profile); ?>" target="_blank" rel="noopener noreferrer"><?php echo $mine ? 'Ver o meu perfil público' : 'Ver o perfil público'; ?></a>
    </p>
    <p class="description"><?php echo esc_html($profile); ?> — partilhe este endereço com os clientes. O código QR só aparece a quem entra com o papel de senior adviser (ou a um administrador).</p>
    <?php endif; ?>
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
                <p class="description">Acrescenta o papel <code>senior_adviser</code> ao papel principal. Não substitui Editor, Autor ou outro papel já atribuído. Só quem pode promover utilizadores vê esta caixa.</p>
            </td>
        </tr>
        <?php endif; ?>
        <tr>
            <th scope="row"><label for="aigov_photo_id">Fotografia</label></th>
            <td>
                <input type="text" class="regular-text" name="aigov_photo_id" id="aigov_photo_id" value="<?php echo esc_attr($photo); ?>">
                <button type="button" class="button" id="aigov_photo_pick">Escolher da biblioteca</button>
                <p class="description">ID do anexo na biblioteca multimédia, ou um URL https da fotografia.</p>
                <p class="description"><strong>Formato da foto:</strong> quadrada 1:1, mínimo 600×600 px, PNG com fundo transparente (sRGB, idealmente abaixo de 200 KB), cabeça e ombros centrados, sem barras ou margens opacas nas laterais. É mostrada num círculo (border-radius 50%, object-fit: cover). O WordPress gera automaticamente uma versão 600×600 cortada ao centro. O círculo do site usa fundo #0B3D5C.</p>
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
                <p class="description">URL da página ou do embed do Zoho Bookings deste consultor. O botão da página pública aponta para o site AI-GOV (<code>/book?consultor=slug</code>), que usa este calendário.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_contact_email">Email de contacto</label></th>
            <td>
                <input type="email" class="regular-text" name="aigov_contact_email" id="aigov_contact_email" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_contact_email', true)); ?>" autocomplete="off">
                <p class="description">Entra no vCard (Guardar contacto). Não aparece na página nem na lista JSON. Vazio = omitido.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_contact_phone">Telefone de contacto</label></th>
            <td>
                <input type="tel" class="regular-text" name="aigov_contact_phone" id="aigov_contact_phone" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_contact_phone', true)); ?>" autocomplete="off" placeholder="+351 …">
                <p class="description">Entra no vCard. Não aparece na página nem na lista JSON. Vazio = omitido.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_public_slug">Slug público</label></th>
            <td>
                <input type="text" class="regular-text" name="aigov_public_slug" id="aigov_public_slug" value="<?php echo esc_attr((string) get_user_meta($user->ID, 'aigov_public_slug', true)); ?>" pattern="[a-z0-9]+(?:-[a-z0-9]+)*">
                <p class="description">Fica no URL (<code>/consultor/slug/</code>). Para o Pedro Martins use <code>pedro-martins</code>. Se gravar o campo vazio, o slug anterior mantém-se.</p>
            </td>
        </tr>
        <?php if ($can_promote) : ?>
        <tr>
            <th scope="row">Destaque</th>
            <td>
                <label for="aigov_featured">
                    <input type="checkbox" name="aigov_featured" id="aigov_featured" value="1" <?php checked(get_user_meta($user->ID, 'aigov_featured', true), '1'); ?>>
                    Destacar no carrossel de Agendar do site público
                </label>
                <p class="description">Só quem pode promover utilizadores altera o destaque e a ordem.</p>
            </td>
        </tr>
        <tr>
            <th scope="row"><label for="aigov_order">Ordem</label></th>
            <td>
                <input type="number" class="small-text" name="aigov_order" id="aigov_order" step="1" value="<?php echo esc_attr((string) (int) get_user_meta($user->ID, 'aigov_order', true)); ?>">
                <p class="description">Número inteiro. A lista ordena por este valor e, em empate, pelo nome.</p>
            </td>
        </tr>
        <tr>
            <th scope="row">Autores dos artigos</th>
            <td>
                <input type="hidden" name="aigov_author_ids_present" value="1">
                <fieldset>
                    <legend class="screen-reader-text">Autores dos artigos</legend>
                    <?php
                    $selected = aigov_author_ids_for($user->ID);
                    $choices = aigov_article_author_choices();
                    if (!$choices) :
                    ?>
                    <p class="description">Não há utilizadores com permissão para editar artigos.</p>
                    <?php
                    else :
                        foreach ($choices as $choice) :
                            $cid = (int) $choice->ID;
                            $is_self = $cid === (int) $user->ID;
                    ?>
                    <label for="aigov_author_<?php echo $cid; ?>" style="display:block;margin:0 0 .35rem;">
                        <input type="checkbox" name="aigov_author_ids[]" id="aigov_author_<?php echo $cid; ?>" value="<?php echo esc_attr((string) $cid); ?>" <?php checked(in_array($cid, $selected, true)); ?> <?php disabled($is_self); ?>>
                        <?php echo esc_html($choice->display_name); ?>
                        <span class="description">(n.º <?php echo $cid; ?><?php echo $is_self ? ', este perfil — entra sempre' : ''; ?>)</span>
                    </label>
                    <?php
                        endforeach;
                    endif;
                    ?>
                </fieldset>
                <p class="description">Quem promove utilizadores escolhe os autores cujos artigos aparecem neste perfil. O próprio consultor entra sempre. Para o Pedro, marcar o utilizador Pedro Martins (admin, n.º 1).</p>
            </td>
        </tr>
        <?php endif; ?>
    </table>
    <?php
}

add_action('show_user_profile', 'aigov_profile_fields');
add_action('edit_user_profile', 'aigov_profile_fields');

function aigov_sanitize_phone($value) {
    $value = trim((string) $value);
    $value = preg_replace('/[^\d+\s().\-]/', '', $value);
    $value = trim((string) preg_replace('/\s+/', ' ', $value));
    if (strlen($value) > 40) {
        $value = substr($value, 0, 40);
    }
    if (!preg_match('/\d/', $value)) {
        return '';
    }
    return $value;
}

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

    $email = isset($_POST['aigov_contact_email']) ? sanitize_email(wp_unslash($_POST['aigov_contact_email'])) : '';
    if ($email !== '' && !is_email($email)) {
        $email = '';
    }
    update_user_meta($user_id, 'aigov_contact_email', $email);

    $phone = isset($_POST['aigov_contact_phone']) ? aigov_sanitize_phone(wp_unslash($_POST['aigov_contact_phone'])) : '';
    update_user_meta($user_id, 'aigov_contact_phone', $phone);

    $slug = isset($_POST['aigov_public_slug']) ? sanitize_title(wp_unslash($_POST['aigov_public_slug'])) : '';
    if ($slug !== '') {
        update_user_meta($user_id, 'aigov_public_slug', $slug);
    }

    if (aigov_user_can_promote()) {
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
        if (!empty($_POST['aigov_author_ids_present'])) {
            update_user_meta($user_id, 'aigov_author_ids', aigov_posted_author_ids());
        }
    }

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
        $medium = wp_get_attachment_image_url($id, 'aigov_adviser_square');
        if (!$medium) {
            $medium = wp_get_attachment_image_url($id, 'medium');
        }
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

function aigov_adviser_rows() {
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
        $email = sanitize_email((string) get_user_meta($user->ID, 'aigov_contact_email', true));
        if ($email !== '' && !is_email($email)) {
            $email = '';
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
            'contact_email' => $email,
            'contact_phone' => aigov_sanitize_phone((string) get_user_meta($user->ID, 'aigov_contact_phone', true)),
            'profile_url' => aigov_profile_url($slug),
            'vcard_url' => aigov_vcard_url($slug),
            'author_ids' => aigov_author_ids_for($user->ID),
        );
    }
    usort($rows, function ($a, $b) {
        if ($a['order'] !== $b['order']) {
            return $a['order'] <=> $b['order'];
        }
        return strcasecmp($a['name'], $b['name']);
    });
    return $rows;
}

function aigov_public_row($row) {
    unset($row['contact_email'], $row['contact_phone']);
    return $row;
}

function aigov_find_adviser($slug) {
    $slug = sanitize_title((string) $slug);
    if ($slug === '') {
        return null;
    }
    foreach (aigov_adviser_rows() as $row) {
        if ($row['slug'] === $slug) {
            return $row;
        }
    }
    return null;
}

function aigov_rest_senior_advisers() {
    $rows = array();
    foreach (aigov_adviser_rows() as $row) {
        $rows[] = aigov_public_row($row);
    }
    $response = rest_ensure_response($rows);
    $response->header('Cache-Control', 'public, max-age=300');
    return $response;
}

function aigov_user_can_see_qr() {
    if (!is_user_logged_in()) {
        return false;
    }
    if (current_user_can('manage_options')) {
        return true;
    }
    $user = wp_get_current_user();
    return $user && in_array('senior_adviser', (array) $user->roles, true);
}

function aigov_rest_qr_card(WP_REST_Request $request) {
    $slug = sanitize_title((string) $request['slug']);
    $row = aigov_find_adviser($slug);
    if (!$row) {
        return new WP_Error('aigov_not_found', 'Consultor não encontrado.', array('status' => 404));
    }
    $response = rest_ensure_response(array(
        'svg' => aigov_qr_asset_url($slug, 'svg'),
        'png' => aigov_qr_asset_url($slug, 'png'),
        'name' => $row['name'],
    ));
    $response->header('Cache-Control', 'private, no-store, max-age=0');
    $response->header('X-Robots-Tag', 'noindex');
    return $response;
}

function aigov_vcard_escape($text) {
    $text = (string) $text;
    $text = str_replace('\\', '\\\\', $text);
    $text = str_replace(array("\r\n", "\r", "\n"), '\n', $text);
    $text = str_replace(';', '\\;', $text);
    $text = str_replace(',', '\\,', $text);
    return $text;
}

function aigov_vcard_fold($line) {
    $limit = 75;
    $length = strlen($line);
    if ($length <= $limit) {
        return $line;
    }
    $out = '';
    $pos = 0;
    $first = true;
    while ($pos < $length) {
        $room = $first ? $limit : ($limit - 1);
        $take = $room;
        if ($pos + $take > $length) {
            $take = $length - $pos;
        } else {
            while ($take > 0 && ($pos + $take) < $length && (ord($line[$pos + $take]) & 0xC0) === 0x80) {
                $take--;
            }
            if ($take < 1) {
                $take = $room;
            }
        }
        $chunk = substr($line, $pos, $take);
        $out .= $first ? $chunk : ("\r\n " . $chunk);
        $first = false;
        $pos += $take;
    }
    return $out;
}

function aigov_vcard_line($left, $value) {
    return aigov_vcard_fold($left . aigov_vcard_escape($value));
}

function aigov_vcard_name_parts($name) {
    $name = trim((string) preg_replace('/\s+/u', ' ', (string) $name));
    if ($name === '') {
        return array('', '', '');
    }
    $parts = preg_split('/\s+/u', $name);
    if (!$parts) {
        return array($name, '', '');
    }
    if (count($parts) === 1) {
        return array($parts[0], '', '');
    }
    $family = array_pop($parts);
    $given = array_shift($parts);
    $additional = implode(' ', $parts);
    return array($family, $given, $additional);
}

function aigov_http_url($value) {
    $value = trim((string) $value);
    if (strpos($value, 'https://') === 0 || strpos($value, 'http://') === 0) {
        return $value;
    }
    return '';
}

function aigov_vcard_body($row) {
    $headline = $row['headline_pt'] !== '' ? $row['headline_pt'] : $row['headline_en'];
    list($family, $given, $additional) = aigov_vcard_name_parts($row['name']);
    $n = aigov_vcard_escape($family) . ';' . aigov_vcard_escape($given) . ';' . aigov_vcard_escape($additional) . ';;';
    $lines = array(
        'BEGIN:VCARD',
        'VERSION:3.0',
        'PRODID:-//AI-GOV//Senior Adviser//PT',
        aigov_vcard_fold('N;CHARSET=UTF-8:' . $n),
        aigov_vcard_line('FN;CHARSET=UTF-8:', $row['name']),
    );
    if ($headline !== '') {
        $lines[] = aigov_vcard_line('TITLE;CHARSET=UTF-8:', $headline);
    }
    $lines[] = aigov_vcard_line('ORG;CHARSET=UTF-8:', 'AI-GOV');
    $profile = aigov_http_url($row['profile_url']);
    if ($profile !== '') {
        $lines[] = aigov_vcard_line('URL:', $profile);
    }
    $linkedin = aigov_http_url($row['linkedin']);
    if ($linkedin !== '') {
        $lines[] = aigov_vcard_line('URL:', $linkedin);
    }
    $photo = '';
    if (is_array($row['photo'])) {
        $photo = aigov_http_url(isset($row['photo']['medium']) ? $row['photo']['medium'] : '');
        if ($photo === '') {
            $photo = aigov_http_url(isset($row['photo']['full']) ? $row['photo']['full'] : '');
        }
    }
    if ($photo !== '') {
        $lines[] = aigov_vcard_line('PHOTO;VALUE=URI:', $photo);
    }
    $booking = aigov_booking_url($row['slug'], 'pt');
    $lines[] = aigov_vcard_line('NOTE;CHARSET=UTF-8:', 'Agendar sessão: ' . $booking);
    if ($row['contact_email'] !== '') {
        $lines[] = aigov_vcard_line('EMAIL;TYPE=INTERNET:', $row['contact_email']);
    }
    if ($row['contact_phone'] !== '') {
        $lines[] = aigov_vcard_line('TEL;TYPE=VOICE:', $row['contact_phone']);
    }
    $lines[] = 'END:VCARD';
    return implode("\r\n", $lines) . "\r\n";
}

function aigov_rest_vcard(WP_REST_Request $request) {
    $slug = sanitize_title((string) $request['slug']);
    $row = aigov_find_adviser($slug);
    if (!$row) {
        return new WP_Error('aigov_not_found', 'Consultor não encontrado.', array('status' => 404));
    }
    $response = new WP_REST_Response(aigov_vcard_body($row), 200);
    $response->header('Content-Type', 'text/vcard; charset=utf-8');
    $response->header('Content-Disposition', 'attachment; filename="' . $slug . '.vcf"');
    $response->header('Cache-Control', 'public, max-age=300');
    $response->header('X-Robots-Tag', 'noindex');
    return $response;
}

function aigov_serve_vcard($served, $result, $request, $server) {
    if ($served || !($result instanceof WP_REST_Response) || !($request instanceof WP_REST_Request)) {
        return $served;
    }
    $route = (string) $request->get_route();
    if (!preg_match('#^/aigov/v1/senior-advisers/[a-z0-9-]+/vcard$#', $route)) {
        return $served;
    }
    if ($result->get_status() !== 200 || !is_string($result->get_data())) {
        return $served;
    }
    $server->send_header('Content-Type', 'text/vcard; charset=utf-8');
    if ($request->get_method() !== 'HEAD') {
        echo $result->get_data();
    }
    return true;
}

add_filter('rest_pre_serve_request', 'aigov_serve_vcard', 10, 4);

add_action('rest_api_init', function () {
    register_rest_route('aigov/v1', '/senior-advisers', array(
        'methods' => 'GET',
        'callback' => 'aigov_rest_senior_advisers',
        'permission_callback' => '__return_true',
    ));
    register_rest_route('aigov/v1', '/senior-advisers/(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)/vcard', array(
        'methods' => 'GET',
        'callback' => 'aigov_rest_vcard',
        'permission_callback' => '__return_true',
    ));
    register_rest_route('aigov/v1', '/senior-advisers/(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)/qr', array(
        'methods' => 'GET',
        'callback' => 'aigov_rest_qr_card',
        'permission_callback' => 'aigov_user_can_see_qr',
    ));
});

function aigov_register_profile_rewrites() {
    add_rewrite_rule('^consultor/([a-z0-9-]+)/?$', 'index.php?aigov_consultor=$matches[1]', 'top');
    add_rewrite_rule('^en/consultor/([a-z0-9-]+)/?$', 'index.php?aigov_consultor=$matches[1]&aigov_consultor_lang=en', 'top');
}

add_action('init', 'aigov_register_profile_rewrites', 10);

add_filter('query_vars', function ($vars) {
    $vars[] = 'aigov_consultor';
    $vars[] = 'aigov_consultor_lang';
    return $vars;
});

function aigov_maybe_flush_rewrites() {
    if (get_option('aigov_advisers_rewrite_version') === AIGOV_ADVISERS_VERSION) {
        return;
    }
    flush_rewrite_rules(false);
    update_option('aigov_advisers_rewrite_version', AIGOV_ADVISERS_VERSION, false);
}

add_action('init', 'aigov_maybe_flush_rewrites', 99);

function aigov_landing_article_url($slug) {
    $slug = sanitize_title((string) $slug);
    if ($slug === '') {
        return '';
    }
    if (strlen($slug) > 3 && substr($slug, -3) === '-en') {
        $base = substr($slug, 0, -3);
        return 'https://www.ai-gov.network/en/article/' . rawurlencode($base);
    }
    return 'https://www.ai-gov.network/article/' . rawurlencode($slug);
}

function aigov_article_author_choices() {
    $users = get_users(array(
        'capability' => 'edit_posts',
        'orderby' => 'display_name',
        'order' => 'ASC',
    ));
    if (!$users) {
        $users = get_users(array(
            'role__in' => array('administrator', 'editor', 'author', 'contributor'),
            'orderby' => 'display_name',
            'order' => 'ASC',
        ));
    }
    $choices = array();
    foreach ($users as $user) {
        if ($user instanceof WP_User && user_can($user, 'edit_posts')) {
            $choices[] = $user;
        }
    }
    return $choices;
}

function aigov_stored_author_ids($user_id) {
    $raw = get_user_meta($user_id, 'aigov_author_ids', true);
    if (!is_array($raw)) {
        return array();
    }
    $ids = array();
    foreach ($raw as $id) {
        $id = (int) $id;
        if ($id > 0) {
            $ids[$id] = $id;
        }
    }
    return array_values($ids);
}

function aigov_author_ids_for($user_id) {
    $ids = aigov_stored_author_ids($user_id);
    $ids[] = (int) $user_id;
    $clean = array();
    foreach ($ids as $id) {
        $id = (int) $id;
        if ($id > 0) {
            $clean[$id] = $id;
        }
    }
    $clean = array_values($clean);
    sort($clean, SORT_NUMERIC);
    return $clean;
}

function aigov_posted_author_ids() {
    $allowed = array();
    foreach (aigov_article_author_choices() as $choice) {
        $allowed[(int) $choice->ID] = true;
    }
    $posted = isset($_POST['aigov_author_ids']) ? (array) wp_unslash($_POST['aigov_author_ids']) : array();
    $clean = array();
    foreach ($posted as $id) {
        $id = (int) $id;
        if ($id > 0 && !empty($allowed[$id])) {
            $clean[$id] = $id;
        }
    }
    return array_values($clean);
}

function aigov_profile_articles($user_id) {
    $user_id = (int) $user_id;
    if ($user_id < 1) {
        return array();
    }
    $author_ids = aigov_author_ids_for($user_id);
    $query = new WP_Query(array(
        'author__in' => $author_ids,
        'post_type' => 'post',
        'post_status' => 'publish',
        'orderby' => 'date',
        'order' => 'DESC',
        'posts_per_page' => 10,
        'no_found_rows' => true,
        'ignore_sticky_posts' => true,
    ));
    $items = array();
    foreach ((array) $query->posts as $post) {
        $url = aigov_landing_article_url($post->post_name);
        $title = get_the_title($post);
        if ($url === '' || $title === '') {
            continue;
        }
        $items[] = array(
            'title' => $title,
            'date' => mysql2date('Y-m-d', $post->post_date),
            'url' => $url,
        );
    }
    wp_reset_postdata();
    return $items;
}

function aigov_request_lang() {
    $lang = get_query_var('aigov_consultor_lang') === 'en' ? 'en' : 'pt';
    $query = isset($_GET['lang']) ? strtolower(sanitize_key(wp_unslash($_GET['lang']))) : '';
    if ($query === 'en' || $query === 'pt') {
        $lang = $query;
    }
    return $lang;
}

function aigov_plain_text($value) {
    $text = trim(wp_strip_all_tags((string) $value));
    $text = preg_replace('/\s+/u', ' ', $text);
    return trim((string) $text);
}

function aigov_meta_description($headline, $bio) {
    $headline = aigov_plain_text($headline);
    $bio = aigov_plain_text($bio);
    if ($headline !== '' && $bio !== '') {
        $text = $headline . '. ' . $bio;
    } else {
        $text = $headline !== '' ? $headline : $bio;
    }
    if (function_exists('mb_strlen') && mb_strlen($text) > 160) {
        $cut = mb_substr($text, 0, 157);
        $cut = preg_replace('/\s+\S*$/u', '', $cut);
        $text = rtrim((string) $cut, '.,;:') . '…';
    }
    return $text;
}

function aigov_bio_html($bio) {
    $bio = trim((string) $bio);
    if ($bio === '') {
        return '';
    }
    if (strpos($bio, '<') === false) {
        $html = '';
        foreach (preg_split("/\n{2,}/", $bio) as $part) {
            $part = trim($part);
            if ($part === '') {
                continue;
            }
            $html .= '<p>' . nl2br(esc_html($part)) . '</p>';
        }
        return $html;
    }
    return wp_kses_post($bio);
}

function aigov_initials($name) {
    $parts = preg_split('/\s+/u', trim((string) $name));
    $letters = '';
    if (is_array($parts)) {
        foreach (array_slice($parts, 0, 2) as $part) {
            if ($part === '') {
                continue;
            }
            $letters .= function_exists('mb_substr')
                ? mb_strtoupper(mb_substr($part, 0, 1))
                : strtoupper(substr($part, 0, 1));
        }
    }
    return $letters !== '' ? $letters : 'AG';
}

function aigov_profile_cache_headers($show_qr) {
    header('Vary: Cookie', false);
    if ($show_qr) {
        if (!defined('DONOTCACHEPAGE')) {
            define('DONOTCACHEPAGE', true);
        }
        nocache_headers();
        header('Cache-Control: private, no-store, max-age=0');
        header('Pragma: no-cache');
        return;
    }
    header('Cache-Control: public, max-age=300');
}

add_action('wp', function () {
    $slug = get_query_var('aigov_consultor');
    if (!$slug || !aigov_user_can_see_qr()) {
        return;
    }
    if (!defined('DONOTCACHEPAGE')) {
        define('DONOTCACHEPAGE', true);
    }
    nocache_headers();
});

function aigov_send_profile_html($status, $html, $show_qr) {
    status_header($status);
    aigov_profile_cache_headers($show_qr);
    header('Content-Type: text/html; charset=utf-8');
    if ($status === 200) {
        header('X-Robots-Tag: index, follow');
    } else {
        header('X-Robots-Tag: noindex');
    }
    echo $html;
    exit;
}

function aigov_profile_styles() {
    return <<<'CSS'
@font-face{font-family:'Barlow';font-style:normal;font-weight:400;font-display:swap;src:url('https://www.ai-gov.network/static/fonts/barlow-latin-400-normal.woff2') format('woff2');}
@font-face{font-family:'Barlow';font-style:normal;font-weight:500;font-display:swap;src:url('https://www.ai-gov.network/static/fonts/barlow-latin-500-normal.woff2') format('woff2');}
@font-face{font-family:'Barlow Condensed';font-style:normal;font-weight:700;font-display:swap;src:url('https://www.ai-gov.network/static/fonts/barlow-condensed-latin-700-normal.woff2') format('woff2');}
:root{--navy:#0b1f33;--ink:#1a2d3d;--teal:#1a9e8a;--teal-dark:#0d6e5f;--cream:#f5f3ee;--muted:#5a6a78;--line:rgba(11,31,51,.12);}
*{box-sizing:border-box;}
html,body{margin:0;min-height:100%;background:var(--cream);color:var(--ink);font-family:Barlow,Segoe UI,sans-serif;font-size:1.05rem;line-height:1.6;}
a{color:var(--teal);}
a:hover{color:var(--teal-dark);}
a:focus-visible,button:focus-visible{outline:2px solid var(--teal);outline-offset:3px;}
.top{background:var(--navy);color:#f5f3ee;}
.top-inner{max-width:44rem;margin:0 auto;padding:1rem 1.25rem;display:flex;align-items:center;justify-content:space-between;gap:1rem;}
.brand{color:#fff;text-decoration:none;font-family:'Barlow Condensed',sans-serif;font-weight:700;letter-spacing:.16em;text-transform:uppercase;font-size:1rem;}
.brand:hover{color:#fff;}
.langs{display:flex;gap:.35rem;font-size:.82rem;letter-spacing:.08em;text-transform:uppercase;}
.langs a{color:rgba(245,243,238,.72);text-decoration:none;padding:.2rem .35rem;}
.langs a[aria-current="true"],.langs a:hover{color:#fff;}
main{max-width:44rem;margin:0 auto;padding:1.75rem 1.25rem 3rem;}
.eyebrow{margin:0 0 .8rem;color:var(--teal);font-size:.75rem;font-weight:500;letter-spacing:.18em;text-transform:uppercase;}
.hero{display:flex;flex-direction:column;gap:1rem;margin-bottom:1.25rem;}
.photo,.initials{width:7.5rem;height:7.5rem;border-radius:50%;flex:0 0 auto;background:#0B3D5C;border:0;overflow:hidden;object-fit:cover;object-position:center top;}
.photo{display:block;}
.initials{display:flex;align-items:center;justify-content:center;color:#fff;font-family:'Barlow Condensed',sans-serif;font-weight:700;font-size:2rem;letter-spacing:.04em;}
.articles{margin-top:2rem;}
.articles h2{margin:0 0 .75rem;font-family:'Barlow Condensed',sans-serif;font-size:1.45rem;letter-spacing:.04em;text-transform:uppercase;color:var(--navy);}
.articles ul{list-style:none;margin:0;padding:0;}
.articles li{display:flex;flex-direction:column;gap:.15rem;padding:.8rem 0;border-top:1px solid var(--line);}
.articles time{color:var(--muted);font-size:.82rem;letter-spacing:.04em;}
.articles a{color:var(--navy);font-weight:500;text-decoration:none;}
.articles a:hover{color:var(--teal);}
h1{margin:0;font-family:'Barlow Condensed',sans-serif;font-weight:700;font-size:clamp(2.4rem,8vw,3.4rem);line-height:.95;letter-spacing:.01em;text-transform:uppercase;color:var(--navy);}
.headline{margin:.45rem 0 0;color:var(--ink);font-weight:500;}
.bio p{margin:0 0 1rem;max-width:68ch;}
.actions{display:flex;flex-direction:column;gap:.7rem;margin:1.25rem 0 0;}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:3rem;padding:.75rem 1.1rem;text-decoration:none;font-weight:500;letter-spacing:.08em;text-transform:uppercase;font-size:.86rem;}
.btn-primary{background:var(--teal);color:#fff;}
.btn-primary:hover{background:var(--teal-dark);color:#fff;}
.btn-ghost{background:transparent;color:var(--navy);border:1px solid var(--navy);}
.btn-ghost:hover{border-color:var(--teal);color:var(--teal);}
.links{margin-top:.85rem;}
.qr{margin-top:2rem;padding:1.1rem;background:#fff;border:1px solid var(--line);}
.qr h2{margin:0 0 .75rem;font-family:'Barlow Condensed',sans-serif;font-size:1.45rem;letter-spacing:.04em;text-transform:uppercase;color:var(--navy);}
.qr img{width:10.5rem;height:10.5rem;background:#fff;display:block;}
.qr-actions{display:flex;flex-wrap:wrap;gap:.75rem;margin-top:.75rem;}
.qr-note{margin:.75rem 0 0;color:var(--muted);font-size:.92rem;}
.foot{max-width:44rem;margin:0 auto;padding:0 1.25rem 2rem;color:var(--muted);font-size:.82rem;}
.foot a{color:var(--muted);}
@media (min-width:720px){
  .hero{flex-direction:row;align-items:center;}
  .actions{flex-direction:row;flex-wrap:wrap;align-items:center;}
  .btn{min-width:12rem;}
}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto;}}
CSS;
}

function aigov_profile_document($row, $lang, $show_qr) {
    $en = $lang === 'en';
    $slug = $row['slug'];
    $headline = $en ? ($row['headline_en'] !== '' ? $row['headline_en'] : $row['headline_pt']) : ($row['headline_pt'] !== '' ? $row['headline_pt'] : $row['headline_en']);
    $bio = $en ? ($row['bio_en'] !== '' ? $row['bio_en'] : $row['bio_pt']) : ($row['bio_pt'] !== '' ? $row['bio_pt'] : $row['bio_en']);
    $canonical = aigov_profile_url($slug, $lang);
    $url_pt = aigov_profile_url($slug, 'pt');
    $url_en = aigov_profile_url($slug, 'en');
    $description = aigov_meta_description($headline, $bio);
    $title = $row['name'] . ($headline !== '' ? ', ' . $headline : '') . ' | AI Governance Network';
    $booking = aigov_booking_url($slug, $lang);
    $vcard = aigov_vcard_url($slug);
    $photo = '';
    if (is_array($row['photo'])) {
        $photo = aigov_http_url(isset($row['photo']['medium']) ? $row['photo']['medium'] : '');
        if ($photo === '') {
            $photo = aigov_http_url(isset($row['photo']['full']) ? $row['photo']['full'] : '');
        }
    }
    $photo_full = is_array($row['photo']) ? aigov_http_url(isset($row['photo']['full']) ? $row['photo']['full'] : '') : '';
    $home = $en ? 'https://www.ai-gov.network/en' : 'https://www.ai-gov.network/';
    $cta = $en ? 'Book a session' : 'Agendar sessão';
    $save = $en ? 'Save contact' : 'Guardar contacto';
    $linkedin_label = 'LinkedIn';
    $articles = aigov_profile_articles($row['id']);
    $articles_title = $en ? 'Published articles' : 'Artigos publicados';
    $qr_title = $en ? 'Digital card' : 'Cartão digital';
    $qr_png = $en ? 'Download PNG' : 'Descarregar PNG';
    $qr_alt = $en ? ('QR code for ' . $row['name']) : ('Código QR do perfil de ' . $row['name']);
    $qr_note = $en
        ? 'Shown only while a senior adviser is signed in. Anyone who opens the link without a session sees the profile and can save the contact.'
        : 'Visível apenas com uma sessão de senior adviser. Quem abre o link sem sessão vê o perfil e pode guardar o contacto.';
    $person = array(
        '@type' => 'Person',
        'name' => $row['name'],
        'url' => $canonical,
        'worksFor' => array(
            '@type' => 'Organization',
            'name' => 'AI Governance Network',
            'url' => 'https://www.ai-gov.network/',
        ),
    );
    if ($headline !== '') {
        $person['jobTitle'] = $headline;
    }
    if ($description !== '') {
        $person['description'] = $description;
    }
    if ($photo_full !== '') {
        $person['image'] = $photo_full;
    }
    if (aigov_http_url($row['linkedin']) !== '') {
        $person['sameAs'] = array($row['linkedin']);
    }
    $json = wp_json_encode(array(
        '@context' => 'https://schema.org',
        '@type' => 'ProfilePage',
        'url' => $canonical,
        'inLanguage' => $en ? 'en' : 'pt-PT',
        'mainEntity' => $person,
    ), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    $json = str_replace(array('<', '&'), array('\\u003c', '\\u0026'), (string) $json);

    $html_lang = $en ? 'en' : 'pt';
    $og_locale = $en ? 'en_GB' : 'pt_PT';
    ob_start();
    ?>
<!DOCTYPE html>
<html lang="<?php echo esc_attr($html_lang); ?>">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?php echo esc_html($title); ?></title>
<meta name="description" content="<?php echo esc_attr($description); ?>">
<meta name="robots" content="index, follow">
<link rel="canonical" href="<?php echo esc_url($canonical); ?>">
<link rel="alternate" hreflang="pt-PT" href="<?php echo esc_url($url_pt); ?>">
<link rel="alternate" hreflang="en" href="<?php echo esc_url($url_en); ?>">
<link rel="alternate" hreflang="x-default" href="<?php echo esc_url($url_pt); ?>">
<meta property="og:type" content="profile">
<meta property="og:site_name" content="AI Governance Network">
<meta property="og:locale" content="<?php echo esc_attr($og_locale); ?>">
<meta property="og:title" content="<?php echo esc_attr($title); ?>">
<meta property="og:description" content="<?php echo esc_attr($description); ?>">
<meta property="og:url" content="<?php echo esc_url($canonical); ?>">
<?php if ($photo_full !== '') : ?>
<meta property="og:image" content="<?php echo esc_url($photo_full); ?>">
<?php endif; ?>
<script type="application/ld+json"><?php echo $json; ?></script>
<style><?php echo aigov_profile_styles(); ?></style>
</head>
<body>
<header class="top">
  <div class="top-inner">
    <a class="brand" href="<?php echo esc_url($home); ?>">AI-GOV</a>
    <nav class="langs" aria-label="<?php echo $en ? 'Language' : 'Idioma'; ?>">
      <a href="<?php echo esc_url($url_pt); ?>"<?php echo $en ? '' : ' aria-current="true"'; ?> hreflang="pt-PT" lang="pt">PT</a>
      <a href="<?php echo esc_url($url_en); ?>"<?php echo $en ? ' aria-current="true"' : ''; ?> hreflang="en" lang="en">EN</a>
    </nav>
  </div>
</header>
<main>
  <p class="eyebrow">Senior Adviser</p>
  <div class="hero">
    <?php if ($photo !== '') : ?>
    <img class="photo" src="<?php echo esc_url($photo); ?>" alt="">
    <?php else : ?>
    <span class="initials" aria-hidden="true"><?php echo esc_html(aigov_initials($row['name'])); ?></span>
    <?php endif; ?>
    <div>
      <h1><?php echo esc_html($row['name']); ?></h1>
      <?php if ($headline !== '') : ?><p class="headline"><?php echo esc_html($headline); ?></p><?php endif; ?>
    </div>
  </div>
  <div class="bio"><?php echo aigov_bio_html($bio); ?></div>
  <div class="actions">
    <a class="btn btn-primary" href="<?php echo esc_url($booking); ?>"><?php echo esc_html($cta); ?></a>
    <a class="btn btn-ghost" href="<?php echo esc_url($vcard); ?>"><?php echo esc_html($save); ?></a>
  </div>
  <?php if (aigov_http_url($row['linkedin']) !== '') : ?>
  <p class="links"><a href="<?php echo esc_url($row['linkedin']); ?>" rel="noopener noreferrer"><?php echo esc_html($linkedin_label); ?></a></p>
  <?php endif; ?>
  <?php if ($articles) : ?>
  <section class="articles" aria-labelledby="aigov-articles-title">
    <h2 id="aigov-articles-title"><?php echo esc_html($articles_title); ?></h2>
    <ul>
      <?php foreach ($articles as $item) : ?>
      <li>
        <time datetime="<?php echo esc_attr($item['date']); ?>"><?php echo esc_html($item['date']); ?></time>
        <a href="<?php echo esc_url($item['url']); ?>"><?php echo esc_html($item['title']); ?></a>
      </li>
      <?php endforeach; ?>
    </ul>
  </section>
  <?php endif; ?>
  <?php if ($show_qr) : ?>
  <div id="aigov-qr" hidden
    data-endpoint="<?php echo esc_url(rest_url('aigov/v1/senior-advisers/' . $slug . '/qr')); ?>"
    data-nonce="<?php echo esc_attr(wp_create_nonce('wp_rest')); ?>"
    data-title="<?php echo esc_attr($qr_title); ?>"
    data-png="<?php echo esc_attr($qr_png); ?>"
    data-alt="<?php echo esc_attr($qr_alt); ?>"
    data-note="<?php echo esc_attr($qr_note); ?>"></div>
  <script>
  (function () {
    var root = document.getElementById('aigov-qr');
    if (!root || !window.fetch) return;
    var endpoint = root.getAttribute('data-endpoint');
    var nonce = root.getAttribute('data-nonce');
    if (!endpoint || !nonce) return;
    fetch(endpoint, { credentials: 'same-origin', headers: { 'X-WP-Nonce': nonce, 'Accept': 'application/json' } })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data || !data.svg) return;
        var section = document.createElement('section');
        section.className = 'qr';
        section.setAttribute('aria-labelledby', 'aigov-qr-title');
        var heading = document.createElement('h2');
        heading.id = 'aigov-qr-title';
        heading.textContent = root.getAttribute('data-title') || '';
        var image = document.createElement('img');
        image.src = data.svg;
        image.width = 168;
        image.height = 168;
        image.alt = root.getAttribute('data-alt') || '';
        var actions = document.createElement('div');
        actions.className = 'qr-actions';
        var link = document.createElement('a');
        link.href = data.png;
        link.setAttribute('download', '');
        link.textContent = root.getAttribute('data-png') || 'PNG';
        actions.appendChild(link);
        var note = document.createElement('p');
        note.className = 'qr-note';
        note.textContent = root.getAttribute('data-note') || '';
        section.appendChild(heading);
        section.appendChild(image);
        section.appendChild(actions);
        if (note.textContent) section.appendChild(note);
        root.hidden = false;
        root.appendChild(section);
      })
      .catch(function () {});
  })();
  </script>
  <?php endif; ?>
</main>
<p class="foot"><a href="<?php echo esc_url($home); ?>">AI Governance Network</a></p>
</body>
</html>
    <?php
    return (string) ob_get_clean();
}

function aigov_missing_profile_document($lang) {
    $en = $lang === 'en';
    $title = $en ? 'Adviser not found | AI Governance Network' : 'Consultor não encontrado | AI Governance Network';
    $message = $en ? 'This adviser page does not exist.' : 'Esta página de consultor não existe.';
    $home = $en ? 'https://www.ai-gov.network/en' : 'https://www.ai-gov.network/';
    $home_label = $en ? 'Back to AI-GOV' : 'Voltar ao AI-GOV';
    ob_start();
    ?>
<!DOCTYPE html>
<html lang="<?php echo $en ? 'en' : 'pt'; ?>">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><?php echo esc_html($title); ?></title>
<meta name="robots" content="noindex">
<style><?php echo aigov_profile_styles(); ?></style>
</head>
<body>
<header class="top"><div class="top-inner"><a class="brand" href="<?php echo esc_url($home); ?>">AI-GOV</a></div></header>
<main>
  <h1><?php echo esc_html($en ? 'Not found' : 'Não encontrado'); ?></h1>
  <p><?php echo esc_html($message); ?></p>
  <p class="actions"><a class="btn btn-primary" href="<?php echo esc_url($home); ?>"><?php echo esc_html($home_label); ?></a></p>
</main>
</body>
</html>
    <?php
    return (string) ob_get_clean();
}

function aigov_render_public_profile() {
    $slug = sanitize_title((string) get_query_var('aigov_consultor'));
    if ($slug === '') {
        return;
    }
    $lang = aigov_request_lang();
    $show_qr = aigov_user_can_see_qr();
    $row = aigov_find_adviser($slug);
    if (!$row) {
        aigov_send_profile_html(404, aigov_missing_profile_document($lang), $show_qr);
    }
    aigov_send_profile_html(200, aigov_profile_document($row, $lang, $show_qr), $show_qr);
}

add_action('template_redirect', 'aigov_render_public_profile', 0);
