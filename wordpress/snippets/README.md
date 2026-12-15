# Snippet Senior Advisers

O site público lê os perfis em `https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers`. Enquanto essa rota não existir, ou não devolver ninguém, a landing page mostra só o Pedro Martins. Depois de activar este snippet e preencher pelo menos um utilizador, a lista do WordPress passa a ser a fonte.

A página que o consultor partilha com os clientes fica na plataforma, não no site público:

`https://platform.ai-gov.network/consultor/<slug>/`

Em inglês: `https://platform.ai-gov.network/en/consultor/<slug>/` (o mesmo efeito com `?lang=en`).

## Actualizar para a versão 4

1. No WordPress, abra **Snippets** e edite o snippet **Senior Advisers** (ou crie-o, se ainda não existir).
2. Substitua o PHP pelo conteúdo actual de `senior-advisers.php`. Não acrescente `<?php`.
3. **Run snippet everywhere** (em todo o lado). Grave e deixe activo.
4. Abra `https://platform.ai-gov.network/consultor/pedro-martins/` (use o slug real).
5. Se essa morada der 404, vá a **Definições → Ligações permanentes** e carregue em **Guardar**. Não é preciso mudar a estrutura. Isto regrava as regras de URL. O snippet também tenta fazê-lo uma vez, quando a versão muda.

Cada senior adviser edita a própria página em **Utilizadores → Perfil** (ou **Utilizadores → Editar**, no caso de um administrador). No fim do formulário está a secção **Senior Adviser**, com o link **Ver o meu perfil público**.

Só uma conta que possa promover utilizadores (`promote_users`, em geral um administrador) marca o papel **Senior Adviser**, o destaque e a ordem. O consultor edita fotografia, títulos, biografias, LinkedIn, marcação Zoho, slug, email e telefone de contacto.

## Colar no Code Snippets

1. Entre no WordPress com uma conta de administrador.
2. Abra **Snippets → Add New** (plugin Code Snippets).
3. Nome: `Senior Advisers`.
4. Tipo: PHP.
5. Copie o conteúdo de `senior-advisers.php` para o editor. Não acrescente `<?php`: o plugin já executa o snippet como PHP.
6. Em **Run snippet**, escolha **Run snippet everywhere** (em todo o lado). Não use "apenas no admin": a rota pública e a página `/consultor/` têm de responder no site.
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

Abra **Utilizadores → Perfil** (o próprio) ou **Utilizadores → Editar**. A secção **Senior Adviser** aparece a quem pode editar aquele utilizador, incluindo o próprio.

| Campo | O que escrever |
| --- | --- |
| Fotografia | ID do anexo na biblioteca, ou um URL `https://…`. O botão **Escolher da biblioteca** preenche o ID. |
| Título (pt-PT) e (EN) | Uma linha. Exemplo: `Senior Adviser, AI Governance & Strategy`. |
| Biografia (pt-PT) e (EN) | Texto do perfil. HTML simples é limpo com `wp_kses_post`. |
| LinkedIn | URL completo do perfil. |
| Marcação | URL da página ou do embed do Zoho Bookings desse consultor. O botão **Agendar sessão** da página pública aponta para `https://www.ai-gov.network/book?consultor=<slug>`. |
| Email de contacto | Opcional. Entra só no vCard. Vazio = omitido. Não sai na lista JSON nem na página. |
| Telefone de contacto | Opcional. O mesmo critério do email. |
| Slug público | Minúsculas e hífenes, sem espaços. Para o Pedro Martins use `pedro-martins`. Se gravar o campo vazio, o slug anterior não é apagado. |
| Destaque | Só para quem promove utilizadores. Realça o cartão no carrossel de Agendar. Se ninguém estiver em destaque, o site usa `pedro-martins`. |
| Ordem | Só para quem promove utilizadores. Inteiro. A lista ordena por este número e, em empate, pelo nome. `0` vem primeiro. |
| Autores dos artigos | Só para quem promove utilizadores. Caixas dos utilizadores que podem editar artigos. O próprio consultor entra sempre. Para o Pedro, marcar o utilizador Pedro Martins (admin, n.º 1) em Autores dos artigos. |

Grave o perfil no fim da página.

## O que a página pública mostra

- Fotografia, nome, título, biografia e LinkedIn.
- Botão **Agendar sessão** / **Book a session** para o site público.
- Botão **Guardar contacto** / **Save contact**, que descarrega um vCard 3.0 (`.vcf`). Quem tem sessão de senior adviser também o vê.
- **Artigos publicados** / **Published articles**: os 10 artigos mais recentes dos autores ligados a este perfil (`author_ids`), do mais novo para o mais antigo. Cada título liga ao site público (`/article/<slug>`, ou `/en/article/<slug>` quando o slug termina em `-en`). Se não houver artigos, a secção não aparece.
- Código QR só quando o visitante tem sessão iniciada e o papel `senior_adviser` (ou é administrador). O HTML anónimo não traz a imagem. O browser pede `GET /wp-json/aigov/v1/senior-advisers/<slug>/qr` com o nonce de sessão. Sem sessão a rota responde 401. A variante com sessão envia `Cache-Control: private, no-store` e `DONOTCACHEPAGE`, para uma cache de página não gravar o QR e o entregar a outra pessoa. O site público já não mostra este bloco.

## Versão 4

Os artigos do site estão no utilizador administrador (n.º 1), não no perfil de senior adviser. Em **Autores dos artigos**, para o Pedro, marcar o utilizador Pedro Martins (admin, n.º 1). O id do próprio consultor entra sempre. A lista JSON passa a incluir `author_ids` (inteiros, sem repetidos). A página e a landing pedem os artigos desses autores.

## Versão 3

- Lista de artigos na página `/consultor/<slug>/`, como acima.
- Tamanho de imagem `aigov_adviser_square`: 600×600, corte ao centro (1:1). O endpoint, a página e o vCard usam esta miniatura, com recuo para `medium` e depois para a imagem completa.
- No perfil do utilizador, por baixo de Fotografia, fica o formato pedido: PNG quadrado, fundo transparente, círculo no site com fundo `#0B3D5C`. Fotos já na biblioteca só ganham o corte novo depois de regenerar as miniaturas.

O vCard sai de `GET /wp-json/aigov/v1/senior-advisers/<slug>/vcard` com `Content-Type: text/vcard; charset=utf-8` e `Content-Disposition: attachment; filename=<slug>.vcf`. Traz nome, título, organização AI-GOV, URL da página, LinkedIn, fotografia, nota com o link de marcação e, se estiverem preenchidos, email e telefone. As linhas usam CRLF, escapam vírgulas e ponto e vírgula, e partem-se aos 75 octetos.

## Confirmar

Abra, num browser sem sessão de administrador:

`https://platform.ai-gov.network/wp-json/aigov/v1/senior-advisers`

A resposta é uma lista JSON. Cada pessoa tem: `id`, `slug`, `name`, `headline_pt`, `headline_en`, `bio_pt`, `bio_en`, `photo` (com `full` e `medium`, ou `null`), `linkedin`, `booking_url`, `featured`, `order`, `profile_url`, `vcard_url` e `author_ids` (inteiros, com o id do próprio consultor, sem repetidos). Não inclui email, telefone, login nem papéis. O cabeçalho `Cache-Control` pede cache pública de 5 minutos.

`profile_url` é a página na plataforma (`/consultor/<slug>/`). Enquanto este campo não vier na resposta, a landing continua a mostrar o perfil em `/consultores/<slug>`, sem código QR e com a lista de artigos desse consultor. Quando vem, essa morada redirecciona para a plataforma e o QR (só para quem tem sessão de senior adviser) aponta para ela.

Se a lista vier vazia, confirme que a caixa **Senior Adviser** está marcada e o snippet está activo em todo o lado.
