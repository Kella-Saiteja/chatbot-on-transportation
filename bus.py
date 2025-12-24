import pandas as pd
from flask import Flask, request, jsonify, render_template_string
from fuzzywuzzy import process
import re
import networkx as nx

# --- 1. Load and Prepare Data ---
# Note: Ensure "vijayawada_city_buses_routes.xlsx" is in the same directory as this script.
try:
    df = pd.read_excel("vijayawada_city_buses_routes.xlsx")
    df["Bus No."] = df["Bus No."].astype(str).str.strip().str.upper()
    df["From"] = df["From"].astype(str).str.lower()
    df["To"] = df["To"].astype(str).str.lower()
    df["Via / Major Stops"] = df["Via / Major Stops"].astype(str).str.lower()
    df.fillna("", inplace=True)
except FileNotFoundError:
    print("Error: 'vijayawada_city_buses_routes.xlsx' not found.")
    print("Please make sure the Excel file is in the same folder as this script.")
    exit()


# --- 2. Build Bus Route Network (Graph) ---
def build_route_graph(dataf):
    G = nx.Graph()
    edge_buses = {}
    all_stops = set()

    for _, row in dataf.iterrows():
        # Split route string by '→' and clean up each stop
        stops_via = [s.strip() for s in row['Via / Major Stops'].split('→')]
        # Combine From, Via, and To stops into a single list
        stops = [row['From']] + stops_via + [row['To']]
        # Filter out any empty strings that might result from splitting
        stops = [s for s in stops if s]
        
        # Add all unique stops to the set
        all_stops.update(stops)

        # Create edges between consecutive stops
        for i in range(len(stops) - 1):
            stop1, stop2 = stops[i], stops[i+1]
            G.add_edge(stop1, stop2)
            edge = tuple(sorted((stop1, stop2)))
            if edge not in edge_buses:
                edge_buses[edge] = set()
            edge_buses[edge].add(row['Bus No.'])
            
    return G, edge_buses, list(all_stops)

bus_graph, edge_buses_lookup, all_stop_names = build_route_graph(df)


# --- 3. HTML, CSS, and JavaScript Template ---
html_template = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Vijayawada Bus Assistant</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Inter', sans-serif; }
        #chat-window { scroll-behavior: smooth; }
        .bot-message ul, .bot-message ol { margin: 10px 0 0 0; padding-left: 20px; }
        .bot-message li { margin-bottom: 10px; }
        .bot-message .step { font-weight: bold; }
        /* A simple animation for new messages to fade in */
        @keyframes fade-in {
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }
        .animate-fade-in {
            animation: fade-in 0.3s ease-out forwards;
        }
    </style>
</head>
<body class="bg-gray-100 flex items-center justify-center h-screen">
    <div class="w-full max-w-lg bg-white rounded-2xl shadow-2xl flex flex-col h-[90vh]">
        <div class="bg-blue-600 text-white p-6 rounded-t-2xl shadow-lg flex items-center justify-between">
            <div>
                <h1 class="text-2xl font-bold">Vijayawada Bus Assistant</h1>
                <p class="text-sm opacity-90">Your city travel planner</p>
            </div>
            <div class="w-16 h-16 bg-white/20 rounded-full flex items-center justify-center">
                 <svg xmlns="http://www.w3.org/2000/svg" class="h-8 w-8 text-white" viewBox="0 0 20 20" fill="currentColor">
                    <path d="M5.5 16a3.5 3.5 0 01-.369-6.98 4 4 0 117.739 0 3.5 3.5 0 01-.369 6.98" />
                    <path fill-rule="evenodd" d="M7 16a1 1 0 001.447.894l4-2A1 1 0 0013 14V7a1 1 0 00-1.447-.894l-4 2A1 1 0 007 9v7z" clip-rule="evenodd" />
                </svg>
            </div>
        </div>
        <div id="chat-window" class="flex-1 p-6 overflow-y-auto">
            </div>
        <div class="p-6 bg-gray-50 rounded-b-2xl border-t border-gray-200">
            <div class="flex">
                <input type="text" id="user-input" class="flex-1 p-4 border border-gray-300 rounded-l-lg focus:outline-none focus:ring-2 focus:ring-blue-500" placeholder="e.g., from PNBS to Benz Circle">
                <button id="send-btn" class="bg-blue-600 text-white px-6 py-4 rounded-r-lg hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 font-semibold">Send</button>
            </div>
        </div>
    </div>
    <script>
        document.addEventListener("DOMContentLoaded", () => {
            const chatWindow = document.getElementById('chat-window');
            const userInput = document.getElementById('user-input');
            const sendBtn = document.getElementById('send-btn');

            const addMessage = (html, sender) => {
                const messageDiv = document.createElement('div');
                messageDiv.classList.add('flex', 'mb-4', 'animate-fade-in');
                
                const messageBubble = document.createElement('div');
                messageBubble.classList.add('p-4', 'rounded-lg', 'max-w-md', 'shadow-md');

                if (sender === 'user') {
                    messageDiv.classList.add('justify-end');
                    messageBubble.classList.add('bg-gray-200', 'text-gray-800');
                    messageBubble.innerHTML = `<p>${html}</p>`;
                } else { // Bot
                    messageDiv.classList.add('justify-start');
                    messageBubble.classList.add('bg-blue-100', 'text-blue-800', 'bot-message');
                    messageBubble.innerHTML = html;
                }
                
                messageDiv.appendChild(messageBubble);
                chatWindow.appendChild(messageDiv);
                chatWindow.scrollTop = chatWindow.scrollHeight;
            };

            const sendMessage = async () => {
                const query = userInput.value.trim();
                if (!query) return;
                
                addMessage(query, 'user');
                userInput.value = '';

                try {
                    const response = await fetch('/chat', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ query: query })
                    });
                    const data = await response.json();
                    addMessage(data.answer, 'bot');
                } catch (error) {
                    addMessage("Sorry, I'm having trouble connecting. Please try again later.", 'bot');
                    console.error("Error:", error);
                }
            };
            
            sendBtn.addEventListener('click', sendMessage);
            userInput.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') {
                    sendMessage();
                }
            });

            // Initial greeting
            addMessage("Hello! I'm the Vijayawada Bus Assistant. Ask me for bus routes, like <b>'from PNBS to Benz Circle'</b> or <b>'bus 12'</b>.", 'bot');
        });
    </script>
</body>
</html>
"""

# --- 4. Helper Formatting Functions ---
def format_bus_details(matches):
    results = [
        f"<li><strong>Bus {row['Bus No.']}:</strong> Travels from <strong>{row['From'].title()}</strong> to <strong>{row['To'].title()}</strong>."
        f"<br><small><em>Via: {row['Via / Major Stops'].replace('→', ' → ').title()}</em></small></li>"
        for _, row in matches.iterrows()
    ]
    return f"<p>Here are the details I found:</p><ul>{''.join(results)}</ul>"

def format_buses_between_stops(matches, stop1, stop2):
    results = [f"<li><strong>Bus {row['Bus No.']}</strong> ({row['From'].title()} to {row['To'].title()})</li>" for _, row in matches.iterrows()]
    return f"<p>You can take a single bus between <strong>{stop1.title()}</strong> and <strong>{stop2.title()}</strong>:</p><ul>{''.join(results)}</ul>"

def find_and_format_trip_plan(start_stop, end_stop):
    try:
        path = nx.shortest_path(bus_graph, source=start_stop, target=end_stop)
        if len(path) < 2: return ""
        
        response_html = "<p>I couldn't find a single bus for the whole trip, but here's a plan with transfers:</p><ol>"
        current_bus_set = None
        start_of_leg = path[0]

        for i in range(len(path) - 1):
            stop1, stop2 = path[i], path[i+1]
            edge = tuple(sorted((stop1, stop2)))
            buses_for_this_edge = edge_buses_lookup.get(edge, set())
            
            if current_bus_set is None:
                current_bus_set = buses_for_this_edge
                continue

            common_buses = current_bus_set.intersection(buses_for_this_edge)
            
            if not common_buses:
                bus_options = ' or '.join(sorted(list(current_bus_set)))
                response_html += f"<li><span class='step'>Step:</span> From <strong>{start_of_leg.title()}</strong> to <strong>{stop1.title()}</strong>, take bus <strong>{bus_options}</strong>.</li>"
                start_of_leg = stop1
                current_bus_set = buses_for_this_edge
            else:
                current_bus_set = common_buses

        bus_options = ' or '.join(sorted(list(current_bus_set)))
        response_html += f"<li><span class='step'>Step:</span> From <strong>{start_of_leg.title()}</strong> to <strong>{path[-1].title()}</strong>, take bus <strong>{bus_options}</strong>.</li></ol>"
        return response_html
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return ""


# --- 5. Flask App and Routes ---
app = Flask(__name__)

@app.route("/")
def index():
    return render_template_string(html_template)

@app.route("/chat", methods=["POST"])
def chat():
    user_query = request.json.get("query", "").lower()
    
    # --- Intent 1: Handle Conversational Inputs ---
    greetings = ["hi", "hello", "hey", "hii"]
    if any(greet in user_query.split() for greet in greetings):
        return jsonify({"answer": "Hello! How can I help you with your bus travel plans today?"})

    if "thank" in user_query:
        return jsonify({"answer": "You're welcome! 😊 Let me know if there is anything else."})
    
    if "help" in user_query:
        help_text = """I can help you with:<ul>
            <li>Finding a bus route: <b>"bus 15"</b></li>
            <li>Planning a trip: <b>"from PNBS to Benz Circle"</b></li>
            <li>Finding buses between stops: <b>"buses between Gannavaram and Ramavarappadu"</b></li>
        </ul>"""
        return jsonify({"answer": help_text})

    # --- Intent 2: Find Bus by Number ---
    bus_num_match = re.search(r'\b(\d+[a-zA-Z]*)\b', user_query)
    if bus_num_match and "from" not in user_query and "to" not in user_query:
        bus_num = bus_num_match.group(1).upper()
        matches = df[df["Bus No."].str.fullmatch(bus_num, case=False)]
        if not matches.empty:
            return jsonify({"answer": format_bus_details(matches)})

    # --- Intent 3: Plan a Trip (From/To/Between) ---
    trip_plan_match = re.search(r'(?:from|between)\s+(.+)\s+(?:to|and)\s+(.+)', user_query)
    if trip_plan_match:
        stop1_query, stop2_query = trip_plan_match.group(1).strip(), trip_plan_match.group(2).strip()
        
        # Fuzzy match stop names to the known list of stops
        stop1, score1 = process.extractOne(stop1_query, all_stop_names)
        stop2, score2 = process.extractOne(stop2_query, all_stop_names)

        if score1 < 70 or score2 < 70:
             return jsonify({"answer": f"Sorry, I couldn't find one or both of those stops. Please check the spelling."})

        # Logic to find a single bus that contains both stops
        between_matches_list = []
        for _, row in df.iterrows():
            full_route = row['From'] + ' ' + row['Via / Major Stops'] + ' ' + row['To']
            if stop1 in full_route and stop2 in full_route:
                between_matches_list.append(row)
        
        if between_matches_list:
            between_matches_df = pd.DataFrame(between_matches_list)
            return jsonify({"answer": format_buses_between_stops(between_matches_df, stop1, stop2)})
        
        # If no single bus, find a multi-bus trip plan
        trip_plan_html = find_and_format_trip_plan(stop1, stop2)
        if trip_plan_html:
            return jsonify({"answer": trip_plan_html})

    # --- Fallback Response ---
    fallback_text = """I'm sorry, I didn't understand. Please try one of these:<ul>
        <li><b>"bus 15"</b></li>
        <li><b>"from PNBS to Benz Circle"</b></li>
        <li>Type <b>"help"</b> for more options.</li>
    </ul>"""
    return jsonify({"answer": fallback_text})

if __name__ == "__main__":
    app.run(debug=True, port=5002)