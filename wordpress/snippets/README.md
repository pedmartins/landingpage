# Snippet Senior Advisers

O site lê os perfis em `https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers`. Enquanto essa rota não existir, ou não devolver ninguém, a landing page mostra só o Pedro Martins. Depois de activar este snippet e preencher pelo menos um utilizador, a lista do WordPress passa a ser a fonte.

## Colar no Code Snippets

1. Entre no WordPress com uma conta de administrador.
2. Abra **Snippets → Add New** (plugin Code Snippets).
3. Nome: `Senior Advisers`.
4. Tipo: PHP.
5. Copie o conteúdo de `senior-advisers.php` para o editor. Não acrescente `<?php`: o plugin já executa o snippet como PHP.
6. Em **Run snippet**, escolha **Run snippet everywhere** (em todo o lado). Não use "apenas no admin": a rota pública `/wp-json/aigov/v1/senior-advisers` tem de responder no site.
7. Grave e active o snippet.

Na primeira visita, o snippet cria o papel **Senior Adviser** (`senior_adviser`) com a capacidade `read`, se ainda não existir. O `add_role` só corre quando o papel falta.

## O papel é adicional

O ecrã de utilizador do WordPress só deixa escolher um papel na lista. Um consultor pode ser, por exemplo, Autor e Senior Adviser ao mesmo tempo.

No perfil, quem pode promover utilizadores vê a caixa **Senior Adviser**. Marcada, chama `$user->add_role('senior_adviser')`. Desmarcada, chama `$user->remove_role('senior_adviser')`. O papel da lista (Editor, Autor, Subscritor) mantém-se.

O mesmo efeito, numa consola ou noutro snippet, para o utilizador 1:

```php
$user = get_user_by('id', 1);
$user->add_role('senior_adviser');
```

Para tirar só este papel: `$user->remove_role('senior_adviser');`.

## Campos

Abra **Utilizadores → Editar** (ou o próprio perfil). A secção **Senior Adviser** aparece a quem pode editar aquele utilizador, incluindo o próprio.

| Campo | O que escrever |
| --- | --- |
| Fotografia | ID do anexo na biblioteca, ou um URL `https://…`. O botão **Escolher da biblioteca** preenche o ID. |
| Título (pt-PT) e (EN) | Uma linha. Exemplo: `Senior Adviser, AI Governance & Strategy`. |
| Biografia (pt-PT) e (EN) | Texto do perfil. HTML simples é limpo com `wp_kses_post`. |
| LinkedIn | URL completo do perfil. |
| Marcação | URL da página ou do embed do Zoho Bookings desse consultor. |
| Slug público | Minúsculas e hífenes, sem espaços. Para o Pedro Martins use `pedro-martins`, para o URL `/consultores/pedro-martins` se manter. Se gravar o campo vazio, o slug anterior não é apagado. |
| Destaque | A caixa marca o perfil que aparece no logótipo do site. Se ninguém estiver em destaque, o site usa `pedro-martins`. |
| Ordem | Inteiro. A lista ordena por este número e, em empate, pelo nome. `0` vem primeiro. |

Grave o perfil no fim da página.

## Confirmar

Abra, num browser sem sessão de administrador:

`https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers`

A resposta é uma lista JSON. Cada pessoa tem só: `id`, `slug`, `name`, `headline_pt`, `headline_en`, `bio_pt`, `bio_en`, `photo` (com `full` e `medium`, ou `null`), `linkedin`, `booking_url`, `featured`, `order`. Não inclui email, login nem papéis. O cabeçalho `Cache-Control` pede cache pública de 5 minutos.

Se a lista vier vazia, confirme que a caixa **Senior Adviser** está marcada e o snippet está activo em todo o lado.
