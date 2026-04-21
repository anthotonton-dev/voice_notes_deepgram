# Voice Notes → Deepgram → Claude → GitHub + Obsidian v2

Automation n8n qui transcrit des notes vocales Telegram, les structure avec Claude, et les sauvegarde dans Obsidian via GitHub.

## Workflow n8n

**ID** : `JiQF4XcKsDoDuAPz`  
**Instance** : `https://n8n.baptiste.xyz`  
**Status** : Active

## Pipeline

```
📱 Telegram (message vocal)
       ↓
📥 Get Voice File (download binary)
       ↓
🎤 Deepgram STT (nova-2, fr, smart_format)
       ↓  transcript JSON
🤖 Claude Sonnet (structure → Markdown Obsidian)
       ↓  markdown
⚙️  Format Note (génère filename + fullPath)
       ↓
💾 Save to GitHub (anthotonton-dev/obsidian → Inbox/)
       ↓
✅ Telegram Confirmation (preview 600 chars)
```

## Nodes

| Node | Type | Détail |
|------|------|--------|
| Telegram Trigger | telegramTrigger | `Telegram account 10` |
| Get Voice File | telegram (file) | `$json.message.voice.file_id` → binary `data` |
| Deepgram STT | httpRequest POST | `nova-2`, `fr`, `punctuate`, `smart_format` |
| Claude - Structure Note | httpRequest POST | `claude-sonnet-4-20250514`, system prompt Obsidian |
| Format Note | code | génère filename `YYYY-MM-DD_HH-mm-ss_voice-note.md` |
| Save to GitHub | github | repo `obsidian`, path `Inbox/{filename}` |
| Telegram Confirmation | telegram | preview de la note créée |

## Corrections vs v1 (YMxTqFzFr2GTDQJl)

1. **`inputDataFieldName`** : `$json.result.file_path` → `data` (champ binaire réel)
2. **Connexion manquante** : Deepgram → Claude maintenant câblé
3. **Référence transcript** : `$json.text` → `$json.results.channels[0].alternatives[0].transcript`
4. **Paramètres Deepgram** : ajout `model=nova-2`, `language=fr`, `punctuate=true`, `smart_format=true`

## Deepgram API

- **Endpoint** : `https://api.deepgram.com/v1/listen`
- **Auth** : `Authorization: Token d9f182e6b2c735618b6fa8600c25f83f3d7a0d18`
- **Input** : binary audio (`audio/mpeg`)
- **Réponse** : `results.channels[0].alternatives[0].transcript`
