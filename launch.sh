#!/bin/bash
# Launch ToolMap server
cd /home/karthik/Desktop/toolmap
python3 run.py --port 8389 &
SERVER_PID=$!
sleep 8
xdg-open http://127.0.0.1:8389 2>/dev/null || python3 -c "import webbrowser; webbrowser.open('http://127.0.0.1:8389')"
echo "ToolMap running at http://127.0.0.1:8389 (PID: $SERVER_PID)"
echo "Press Ctrl+C to stop"
wait $SERVER_PID
