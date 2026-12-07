# calendar-sync

Copia os períodos ocupados do Zoho Calendar (CalDAV) para um calendário Google dedicado, de 15 em 15 minutos. O Zoho Bookings consulta esse calendário pela ligação ao Google que já existe, e deixa de propor horários em que há compromissos no Zoho.

Só passam horas. Os eventos copiados chamam-se "Ocupado" e são privados: não passam títulos, descrições, locais nem participantes.

## 1. Zoho

1. Zoho Accounts → Security → App Passwords → gerar uma palavra-passe para "calendar-sync".
2. Se tiver vários calendários no Zoho, anote o nome do que quer copiar (fica em `ZOHO_CALENDAR_NAME`).

## 2. Google

1. Google Cloud Console → criar um projecto (por exemplo, "ai-gov-calendar-sync").
2. APIs e serviços → activar a **Google Calendar API**.
3. IAM → Contas de serviço → criar conta de serviço. Não precisa de nenhuma função (role).
4. Na conta de serviço → Chaves → Adicionar chave → JSON. Guarde o ficheiro: é a única cópia.
5. No Google Calendar → criar um calendário novo, "Ocupado (Zoho)".
6. Definições desse calendário → Partilhar com pessoas específicas → adicionar o email da conta de serviço (`…@….iam.gserviceaccount.com`) com **Fazer alterações em eventos**.
7. Na mesma página, em "Integrar calendário", copie o **ID do calendário**.

## 3. Railway

1. No projecto onde está o site: New → GitHub Repo → o mesmo repositório.
2. Settings → **Root Directory**: `/services/calendar-sync`.
3. Settings → **Watch Paths**: `/services/calendar-sync/**`, para o serviço não ser reconstruído a cada alteração do site.
4. Settings → Deploy:
   - **Custom Start Command**: `python sync.py`
   - **Cron Schedule**: `*/15 * * * *` (em UTC, o que não tem importância num intervalo de 15 minutos)
   - **Restart Policy**: `Never`. O script termina sozinho e o Railway lança-o outra vez no ciclo seguinte.

   Estes valores têm de ser definidos à mão no painel: o Railway descontinuou o `railway.json` (Config as Code) e os serviços novos já não o lêem.
5. Variables:

| Variável | Valor |
|---|---|
| `ZOHO_USER` | o seu email Zoho |
| `ZOHO_APP_PASSWORD` | a palavra-passe de aplicação |
| `ZOHO_CALENDAR_NAME` | opcional, o nome do calendário Zoho |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | o conteúdo completo do ficheiro JSON |
| `GOOGLE_CALENDAR_ID` | o ID do calendário "Ocupado (Zoho)" |
| `DRY_RUN` | `true` na primeira execução |

6. Veja os logs da primeira execução. Deve aparecer `Zoho: N ocupados | … criar N`. Se os números fizerem sentido, apague `DRY_RUN`.

## 4. Zoho Bookings

Em **Calendar Connections** → Google Calendar → **Block my conflicting events from**: active o calendário "Ocupado (Zoho)", além do principal.

Teste: crie um evento no Zoho Calendar para daqui a dois dias, espere até 15 minutos e confirme que esse horário desapareceu em https://www.ai-gov.network/book.

## Comportamento

- Janela: de agora até 60 dias (`WINDOW_DAYS`).
- Eventos de dia inteiro não são copiados por omissão, para que aniversários e feriados não bloqueiem dias inteiros. Use `SYNC_ALL_DAY=true` se quiser o contrário.
- Eventos marcados como "livre" ou cancelados no Zoho não são copiados.
- Eventos alterados ou apagados no Zoho são actualizados ou apagados no Google na execução seguinte.
- Salvaguarda: se o Zoho devolver zero eventos e houver mais de 5 bloqueios no Google, o script não apaga nada e termina com erro. Isto evita esvaziar a agenda por uma falha de leitura. `ALLOW_EMPTY=true` desliga esta salvaguarda.
- Atraso máximo: 15 minutos.
