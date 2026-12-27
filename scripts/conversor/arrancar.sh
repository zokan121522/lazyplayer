#!/bin/bash
# Starts the MP4 conversion page (if it is not already running) and opens it.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT="$(cd "$DIR/../.." && pwd)"
URL="http://127.0.0.1:8795"

if ! docker ps --format '{{.Names}}' 2>/dev/null | grep -qx lazyplayer-backend; then
  echo "❌ LazyPlayer no está arrancado. Ábrelo con «Arrancar LazyPlayer» y vuelve a probar."
  exit 2
fi
if ! grep -q '^MEDIA_PATH=' "$PROJECT/.env"; then
  echo "❌ No sé dónde están las películas (falta MEDIA_PATH)."
  exit 3
fi

if ! curl -sf -o /dev/null "$URL/api/state"; then
  nohup python3 "$DIR/server.py" >"$HOME/Library/Logs/lazyplayer-conversor.log" 2>&1 &
  for _ in $(seq 1 20); do
    curl -sf -o /dev/null "$URL/api/state" && break
    sleep 0.5
  done
fi
if ! curl -sf -o /dev/null "$URL/api/state"; then
  echo "❌ La página no arranca. Mira ~/Library/Logs/lazyplayer-conversor.log"
  exit 4
fi

# «Arrancar LazyPlayer» only needs it running: no window, no message.
[ "$1" = "--callado" ] && { echo "✅ Conversor encendido"; exit 0; }

open "$URL"
echo "✅ Página abierta en $URL"

TS="$(command -v tailscale || echo /Applications/Tailscale.app/Contents/MacOS/Tailscale)"
IP="$("$TS" ip -4 2>/dev/null | head -1)"
if [ -n "$IP" ]; then
  echo "📱 En el móvil: http://$IP:8795"
  command -v n8s >/dev/null && n8s notify-telegram "Convertir a MP4: http://$IP:8795 (con Tailscale activado)" >/dev/null 2>&1
else
  echo "⚠ Sin Tailscale en el Mac: no hay enlace para el móvil."
fi
