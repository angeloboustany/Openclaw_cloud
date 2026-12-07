#!/usr/bin/env python3
"""
Agartha / OpenClaw Cloud - Local Interactive Demo Server
Simulates the AWS serverless intelligence backend (API Gateway, Neptune Graph,
OpenSearch, DynamoDB Alerts, SQS/Lambda Pipeline) and the OpenClaw Agent.
Zero external AWS dependencies required.
"""
import os
import sys
import json
import time
import uuid
import hashlib
from datetime import datetime, timezone
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PORT = 8080
STATIC_DIR = os.path.join(os.path.dirname(__file__), 'static')

# In-Memory Knowledge Store & Simulation State

INITIAL_ENTITIES = [
    {
        "id": "ent-01",
        "name": "Viktor Vance",
        "type": "person",
        "confidence": 0.94,
        "aliases": ["GhostOperator", "V. Vance", "Subject-409"],
        "source_url": "https://intel.agartha.internal/dossier/vance",
        "last_seen": "2026-09-29T15:30:00Z",
        "notes": "Suspected principal operator in covert supply-chain access campaigns."
    },
    {
        "id": "ent-02",
        "name": "Apex Cyber Syndicate",
        "type": "organization",
        "confidence": 0.98,
        "aliases": ["ACS", "APT-77", "Cobalt Horizon"],
        "source_url": "https://threatstream.agartha.internal/actors/acs",
        "last_seen": "2026-09-29T17:15:00Z",
        "notes": "State-sponsored advanced persistent threat specializing in critical infrastructure and logistics."
    },
    {
        "id": "ent-03",
        "name": "Titan Logistics Group",
        "type": "organization",
        "confidence": 0.91,
        "aliases": ["TLG Maritime", "Titan Global"],
        "source_url": "https://maritime-registry.internal/entities/titan",
        "last_seen": "2026-09-28T11:00:00Z",
        "notes": "Multinational container shipping and automated port operations conglomerate."
    },
    {
        "id": "ent-04",
        "name": "Quantum Key Gateway",
        "type": "asset",
        "confidence": 0.96,
        "aliases": ["QKG-Subnet-9", "Project Aegis Keyring"],
        "source_url": "https://telemetry.agartha.internal/assets/qkg-9",
        "last_seen": "2026-09-29T18:00:00Z",
        "notes": "Next-gen QKD terminal securing military-industrial cryptographic links."
    },
    {
        "id": "ent-05",
        "name": "Port of Rotterdam Terminal 4",
        "type": "location",
        "confidence": 0.89,
        "aliases": ["Rotterdam-T4", "EuroGate Berth 12"],
        "source_url": "https://geoint.agartha.internal/locations/rotterdam-t4",
        "last_seen": "2026-09-29T12:00:00Z",
        "notes": "High-volume container terminal equipped with automated crane orchestration."
    },
    {
        "id": "ent-06",
        "name": "Project BlackBarrow",
        "type": "event",
        "confidence": 0.93,
        "aliases": ["Op BlackBarrow", "INCIDENT-2026-881"],
        "source_url": "https://reports.agartha.internal/ops/blackbarrow",
        "last_seen": "2026-09-29T16:45:00Z",
        "notes": "Coordinated cyber-physical reconnaissance against automated maritime terminals."
    },
    {
        "id": "ent-07",
        "name": "Dr. Elena Rostova",
        "type": "person",
        "confidence": 0.88,
        "aliases": ["E. Rostova", "Kryptos_Lead"],
        "source_url": "https://academic.agartha.internal/authors/rostova",
        "last_seen": "2026-09-27T14:10:00Z",
        "notes": "Senior quantum cryptography researcher with access to terminal architecture."
    },
    {
        "id": "ent-08",
        "name": "Cerberus Financial Clearing",
        "type": "organization",
        "confidence": 0.92,
        "aliases": ["Cerberus Ltd", "CFC Cayman"],
        "source_url": "https://finintel.agartha.internal/orgs/cerberus",
        "last_seen": "2026-09-28T19:20:00Z",
        "notes": "Offshore conduit entity identified routing illicit cryptocurrency wash cycles."
    },
    {
        "id": "ent-09",
        "name": "ShadowMesh C2",
        "type": "asset",
        "confidence": 0.95,
        "aliases": ["ShadowMesh-Cluster-3", "IP: 198.51.100.77"],
        "source_url": "https://edr.agartha.internal/c2/shadowmesh",
        "last_seen": "2026-09-29T17:50:00Z",
        "notes": "Decentralized mesh command & control infrastructure utilizing encrypted DNS tunneling."
    }
]

INITIAL_EDGES = [
    {"id": "edge-01", "from_id": "ent-01", "to_id": "ent-02", "label": "WORKS_FOR", "confidence": 0.96},
    {"id": "edge-02", "from_id": "ent-01", "to_id": "ent-09", "label": "CONTROLS", "confidence": 0.94},
    {"id": "edge-03", "from_id": "ent-02", "to_id": "ent-06", "label": "EXECUTES", "confidence": 0.97},
    {"id": "edge-04", "from_id": "ent-06", "to_id": "ent-05", "label": "TARGETS", "confidence": 0.92},
    {"id": "edge-05", "from_id": "ent-03", "to_id": "ent-05", "label": "OPERATES_IN", "confidence": 0.90},
    {"id": "edge-06", "from_id": "ent-01", "to_id": "ent-03", "label": "INFILTRATED", "confidence": 0.89},
    {"id": "edge-07", "from_id": "ent-02", "to_id": "ent-04", "label": "RECONNOITERS", "confidence": 0.93},
    {"id": "edge-08", "from_id": "ent-07", "to_id": "ent-04", "label": "DEVELOPED", "confidence": 0.95},
    {"id": "edge-09", "from_id": "ent-08", "to_id": "ent-02", "label": "FUNDS", "confidence": 0.91},
    {"id": "edge-10", "from_id": "ent-03", "to_id": "ent-08", "label": "TRANSFERS_TO", "confidence": 0.85},
    {"id": "edge-11", "from_id": "ent-09", "to_id": "ent-05", "label": "BEACONS_TO", "confidence": 0.88}
]

INITIAL_ALERTS = [
    {
        "id": "alt-801",
        "title": "Direct C2 Beaconing to ShadowMesh Infrastructure Detected",
        "severity": "high",
        "summary": "EDR telemetry identified outbound encrypted DNS queries from Titan Logistics subnet matching known ShadowMesh C2 fingerprints.",
        "entities": ["Titan Logistics Group", "ShadowMesh C2", "Viktor Vance"],
        "score": 0.96,
        "timestamp": "2026-09-29T17:52:10Z",
        "status": "new",
        "recommended_action": "Execute playbook: Isolate infected endpoint and sever C2"
    },
    {
        "id": "alt-802",
        "title": "Quantum Key Gateway Unauthorized Firmware Read Request",
        "severity": "medium",
        "summary": "Internal audit log flagged unexpected memory-dump instruction sent to QKG-Subnet-9 from an unwhitelisted maintenance terminal.",
        "entities": ["Quantum Key Gateway", "Dr. Elena Rostova"],
        "score": 0.82,
        "timestamp": "2026-09-29T16:15:40Z",
        "status": "new",
        "recommended_action": "Verify operator cryptographic key fingerprint and rotate auth tokens"
    },
    {
        "id": "alt-803",
        "title": "New Domain Registration Spoofing Cerberus Financial Portal",
        "severity": "low",
        "summary": "Passive DNS monitoring detected fresh registration of 'cerberus-clearing-auth.net' configured with Let's Encrypt TLS certificate.",
        "entities": ["Cerberus Financial Clearing"],
        "score": 0.68,
        "timestamp": "2026-09-29T14:02:00Z",
        "status": "acknowledged",
        "recommended_action": "Add domain to sinkhole feed and monitor DNS query volumes"
    }
]

INITIAL_INTEL = [
    {
        "item_id": "intel-101",
        "title": "Maritime Supply Chain APT Phishing Wave Disclosed",
        "feed_id": "feed-osint-cyber",
        "source_url": "https://threatpost.example/maritime-apt",
        "summary": "Attackers deploy bespoke loaders disguised as bill-of-lading PDF attachments targeting European container shipping operators.",
        "score": 0.89,
        "published_at": "2026-09-29T16:30:00Z"
    },
    {
        "item_id": "intel-102",
        "title": "Anomalous Traffic Spike at EuroGate Rotterdam Substation",
        "feed_id": "feed-ics-telemetry",
        "source_url": "https://telemetry.rotterdam-port.internal/alerts/sub4",
        "summary": "Operational technology monitoring captured telemetry burst across SCADA subnet controlling gantry cranes.",
        "score": 0.94,
        "published_at": "2026-09-29T17:10:00Z"
    },
    {
        "item_id": "intel-103",
        "title": "Offshore Cryptographic Wash Service Flagged by FinCEN",
        "feed_id": "feed-fin-watchlist",
        "source_url": "https://fincen.gov.internal/advisories/2026-09",
        "summary": "Enforcement notice identifies multi-hop bridge accounts linked to Cerberus Financial Clearing laundering ransoms.",
        "score": 0.84,
        "published_at": "2026-09-29T13:45:00Z"
    }
]

WATCHLISTS = [
    {"id": "w-1", "name": "Apex Cyber Syndicate Threat Tracking", "priority": "high", "terms": ["Apex Cyber Syndicate", "ACS", "APT-77", "ShadowMesh"]},
    {"id": "w-2", "name": "Quantum Key & Cryptographic Exfiltration", "priority": "high", "terms": ["Quantum Key Gateway", "QKG", "Elena Rostova"]},
    {"id": "w-3", "name": "Port of Rotterdam Critical Logistics", "priority": "medium", "terms": ["Titan Logistics", "Rotterdam", "Berth 12"]}
]

state = {
    "entities": list(INITIAL_ENTITIES),
    "edges": list(INITIAL_EDGES),
    "alerts": list(INITIAL_ALERTS),
    "intel": list(INITIAL_INTEL),
    "logs": [
        {"time": "17:52:10", "type": "ALERT", "msg": "EventBridge dispatched 🔴 HIGH alert alt-801 to Operator SNS topic"},
        {"time": "17:50:00", "type": "PIPELINE", "msg": "Neptune graph linker created edge [ShadowMesh C2] -> BEACONS_TO -> [Rotterdam T4]"},
        {"time": "17:15:00", "type": "INGEST", "msg": "Feed poller ingested 'Anomalous Traffic Spike at EuroGate Rotterdam' (score: 0.94)"},
        {"time": "16:45:00", "type": "AGENT", "msg": "OpenClaw agent executed skill: alert_management for operator query"}
    ]
}

# Pipeline Simulation Engine

SAMPLE_BULLETINS = [
    {
        "title": "Flash Advisory: New ShadowMesh C2 Staging Server Activated",
        "body": "Global threat intelligence detects a new Command and Control node associated with Apex Cyber Syndicate coming online at IP 198.51.100.99. Reverse engineering confirms Viktor Vance's custom encryption payload targeting automated freight terminals at Port of Rotterdam Terminal 4.",
        "source_url": "https://threatintel.global/advisories/2026-flash-09",
        "feed_id": "feed-osint-cyber"
    },
    {
        "title": "FinTech Alert: Shell Company ShellNet Initiates Rapid Transfers to Cerberus",
        "body": "Financial monitoring reveals 14 consecutive high-frequency USDT transactions routing from anonymous mixing pools through ShellNet BV directly into Cerberus Financial Clearing accounts, tagged as ransomware proceeds from Titan Logistics Group compromises.",
        "source_url": "https://compliance.fintrack.internal/transfers/7712",
        "feed_id": "feed-fin-watchlist"
    },
    {
        "title": "SCADA Anomaly: Unauthorized Logic Update on Rotterdam Crane Orchestrator",
        "body": "Automated safety interlocks at Port of Rotterdam Terminal 4 triggered following an unscheduled ladder-logic upload. Source IP traces back to Titan Logistics Group internal maintenance subnet previously flagged for beaconing.",
        "source_url": "https://ot-cert.internal/incidents/scada-2026-44",
        "feed_id": "feed-ics-telemetry"
    }
]

def run_pipeline_simulation(item_data):
    """
    Executes the 6-stage Agartha pipeline:
    1. Ingest & SQS FIFO Queue
    2. Content Hash & Deduplication
    3. Relevance Scoring & Classification
    4. NLP Named Entity & Relationship Extraction
    5. Neptune Graph Linking & OpenSearch Vector Store
    6. Watchlist Rule Matching & Alert Dispatch
    """
    title = item_data.get("title", "Untitled Intel Bulletin")
    body = item_data.get("body", "")
    source_url = item_data.get("source_url", "https://manual-ingest.agartha.internal")
    feed_id = item_data.get("feed_id", "feed-manual-operator")
    
    # Stage 1: Ingest & SQS
    sqs_msg_id = f"msg-{uuid.uuid4().hex[:8]}"
    
    # Stage 2: Hash & Dedup
    raw_hash_content = f"{source_url}{title}{body}".encode('utf-8')
    content_hash = hashlib.sha256(raw_hash_content).hexdigest()
    
    # Check if duplicate
    is_duplicate = any(it.get("content_hash") == content_hash for it in state["intel"])
    
    # Stage 3: Scoring
    base_score = 0.85
    if "Apex" in body or "ShadowMesh" in body or "SCADA" in body:
        base_score += 0.09
    score = min(0.99, round(base_score, 2))
    
    # Stage 4: Entity Extraction
    extracted_entities = []
    known_names = [
        ("Viktor Vance", "person"),
        ("Apex Cyber Syndicate", "organization"),
        ("Titan Logistics Group", "organization"),
        ("Quantum Key Gateway", "asset"),
        ("Port of Rotterdam Terminal 4", "location"),
        ("Cerberus Financial Clearing", "organization"),
        ("ShadowMesh C2", "asset")
    ]
    for name, etype in known_names:
        if name.lower() in (title + " " + body).lower():
            extracted_entities.append({"name": name, "type": etype, "confidence": 0.95})
    
    # Extra entities discovered in body
    if "198.51.100.99" in body:
        extracted_entities.append({"name": "IP: 198.51.100.99 (Staging Node)", "type": "asset", "confidence": 0.92})
    if "ShellNet" in body:
        extracted_entities.append({"name": "ShellNet BV", "type": "organization", "confidence": 0.88})
            
    # Stage 5: Neptune Graph Linking
    created_nodes_count = 0
    created_edges_count = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    
    for ent in extracted_entities:
        existing = next((e for e in state["entities"] if e["name"].lower() == ent["name"].lower()), None)
        if not existing:
            new_id = f"ent-{uuid.uuid4().hex[:6]}"
            new_node = {
                "id": new_id,
                "name": ent["name"],
                "type": ent["type"],
                "confidence": ent["confidence"],
                "aliases": [],
                "source_url": source_url,
                "last_seen": now_iso,
                "notes": f"Extracted from intel bulletin: {title[:40]}..."
            }
            state["entities"].append(new_node)
            created_nodes_count += 1
            # Add edge to the main organization if applicable
            state["edges"].append({
                "id": f"edge-{uuid.uuid4().hex[:6]}",
                "from_id": new_id,
                "to_id": "ent-02",  # Apex Cyber Syndicate
                "label": "ASSOCIATED_WITH",
                "confidence": 0.85
            })
            created_edges_count += 1
            
    # Create intel item record
    item_id = f"intel-{uuid.uuid4().hex[:6]}"
    new_intel = {
        "item_id": item_id,
        "title": title,
        "feed_id": feed_id,
        "source_url": source_url,
        "summary": body[:180] + ("..." if len(body) > 180 else ""),
        "score": score,
        "content_hash": content_hash,
        "published_at": now_iso
    }
    state["intel"].insert(0, new_intel)
    
    # Stage 6: Alert Evaluation
    triggered_alerts = []
    for wl in WATCHLISTS:
        matches = [t for t in wl["terms"] if t.lower() in (title + " " + body).lower()]
        if matches:
            alt_id = f"alt-{uuid.uuid4().hex[:6]}"
            severity = "high" if wl["priority"] == "high" else "medium"
            alert_obj = {
                "id": alt_id,
                "title": f"Watchlist Match: {wl['name']}",
                "severity": severity,
                "summary": f"Intel bulletin '{title}' triggered watch rule for terms: {', '.join(matches)}.",
                "entities": [e["name"] for e in extracted_entities],
                "score": score,
                "timestamp": now_iso,
                "status": "new",
                "recommended_action": "Triage alert and verify linked Neptune graph relationships"
            }
            state["alerts"].insert(0, alert_obj)
            triggered_alerts.append(alert_obj)
            
            # Log event
            badge = "🔴 HIGH" if severity == "high" else "🟡 MEDIUM"
            state["logs"].insert(0, {
                "time": datetime.now().strftime("%H:%M:%S"),
                "type": "ALERT",
                "msg": f"EventBridge dispatched {badge} alert {alt_id} for '{wl['name']}'"
            })
            break

    state["logs"].insert(0, {
        "time": datetime.now().strftime("%H:%M:%S"),
        "type": "PIPELINE",
        "msg": f"Pipeline processed '{title[:42]}...' -> SQS -> Dedup -> NER ({len(extracted_entities)} entities) -> Neptune (+{created_nodes_count}N, +{created_edges_count}E)"
    })

    return {
        "status": "success",
        "item_id": item_id,
        "content_hash": content_hash,
        "is_duplicate": is_duplicate,
        "score": score,
        "sqs_message_id": sqs_msg_id,
        "stages": [
            {"stage": 1, "name": "SQS Ingestion Queue", "detail": f"Enqueued in agartha-ingestion-queue.fifo (msg: {sqs_msg_id})", "status": "pass"},
            {"stage": 2, "name": "Content Hashing & Dedup", "detail": f"SHA256: {content_hash[:16]}... (duplicate: {is_duplicate})", "status": "pass"},
            {"stage": 3, "name": "Relevance & Scoring", "detail": f"Calculated relevance score: {score} (threshold: 0.70)", "status": "pass"},
            {"stage": 4, "name": "NLP & Entity Extraction", "detail": f"Identified {len(extracted_entities)} named entities (Bedrock Titan/Claude NER)", "status": "pass"},
            {"stage": 5, "name": "Neptune Graph & OpenSearch Vector Index", "detail": f"Linked {created_nodes_count} new nodes, {created_edges_count} edges; indexed 1536-dim embedding", "status": "pass"},
            {"stage": 6, "name": "Watchlist & Alert Evaluation", "detail": f"Evaluated 3 watch rules, generated {len(triggered_alerts)} priority alerts", "status": "pass"}
        ],
        "extracted_entities": extracted_entities,
        "triggered_alerts": triggered_alerts
    }

# OpenClaw Agent Persona & Skill Simulation

def handle_agent_chat(user_msg):
    """
    Simulates the OpenClaw agent running on ECS Fargate.
    Persona is configured per SOUL.md:
    - Concise and direct. No filler words.
    - Intelligence-analyst style: factual, structured, actionable.
    - Bullet points for findings.
    - 🔴 high priority, 🟡 medium, 🟢 low.
    - Under 300 words.
    """
    msg_clean = user_msg.strip().lower()
    
    # 1. Connection Traversal (X connected to Y) - check first to prevent greedy entity match
    if any(k in msg_clean for k in ["connected", "connection", "relationship", "how is"]):
        return """**[Skill: intel_query | Graph Path Finder]**

**Direct Multi-Hop Traversal:** Viktor Vance ↔ Titan Logistics Group
• **Hop 1:** `Viktor Vance` [CONTROLS] → `ShadowMesh C2` (confidence: 0.94)
• **Hop 2:** `ShadowMesh C2` [BEACONS_TO] → `Port of Rotterdam Terminal 4` (confidence: 0.88)
• **Hop 3:** `Port of Rotterdam Terminal 4` [OPERATES_IN] ← `Titan Logistics Group` (confidence: 0.90)

**Corroborating Evidence:**
• Direct lateral intrusion logged: `Viktor Vance` [INFILTRATED] → `Titan Logistics Group` (confidence: 0.89).
• Financial nexus: Cerberus Financial Clearing serves as conduit for extortion proceeds."""

    # 2. Pipeline / Feed Ingest Status - check before generic 'status'
    if any(k in msg_clean for k in ["pipeline", "feed", "ingest", "intake"]):
        return f"""**[Skill: pipeline_management | SQS & Lambda Health]**

**Pipeline Telemetry:**
• **Ingestion Queue:** SQS FIFO `agartha-ingestion-queue.fifo` (Depth: 0, Latency: 42ms)
• **NLP Extraction:** AWS Bedrock Claude 3.5 Sonnet / Titan NER active (Confidence avg: 0.93)
• **Knowledge Graph:** Neptune Serverless (Total Nodes: {len(state['entities'])}, Edges: {len(state['edges'])})
• **Vector Store:** OpenSearch Serverless (Vectors indexed: {len(state['intel'])})
• **Active Feeds:** 3 active (OSINT, ICS Telemetry, FinCEN Watchlist)

All ingestion stages operational with zero backpressure."""

    # 3. Playbook Execution
    if any(k in msg_clean for k in ["playbook", "isolate", "sever", "contain"]):
        return """**[Skill: playbook | Automation Orchestrator]**

**Playbook Initialized:** `PB-882: Isolate Endpoint & Sever C2 Beaconing`
• 🟢 Step 1: EDR network containment command dispatched to Titan Logistics terminal.
• 🟢 Step 2: Edge firewall rule pushed: Block egress traffic to IP `198.51.100.77` (ShadowMesh C2).
• 🟢 Step 3: Revoked Cognito platform sessions for compromised maintenance accounts.
• 🟢 Step 4: Audit event recorded in S3 compliance vault (`s3://agartha-compliance-vault/audit/2026/`).

**Status:** PLAYBOOK COMPLETED. Threat surface contained."""

    # 4. Recent Alerts & Recommendations
    if any(k in msg_clean for k in ["alert", "recommendation", "warning", "threats", "high-priority"]):
        alert_lines = []
        for a in state["alerts"][:3]:
            icon = "🔴" if a["severity"] == "high" else ("🟡" if a["severity"] == "medium" else "🟢")
            alert_lines.append(f"• {icon} **[{a['severity'].upper()}]** {a['title']} (Score: {a['score']}) - *{a['status']}*\n  Action: {a.get('recommended_action', 'Monitor')}")
        
        response = f"""**[Skill: alert_management | DynamoDB & EventBridge]**

Current Active Alerts:
{chr(10).join(alert_lines)}

**Operator Recommendation:**
Execute automated playbook to sever outbound C2 beaconing on Titan Logistics subnet immediately."""
        return response

    # 5. Query Knowledge Graph / Entities
    if any(k in msg_clean for k in ["who is", "what do we know", "tell me about", "entity", "vance", "apex", "titan", "rostock", "rotterdam", "qkg", "quantum"]):
        matched_entity = None
        for ent in state["entities"]:
            if ent["name"].lower() in msg_clean or any(a.lower() in msg_clean for a in ent.get("aliases", [])):
                matched_entity = ent
                break
        
        if not matched_entity:
            matched_entity = state["entities"][1] if len(state["entities"]) > 1 else state["entities"][0]
            
        conns = []
        for edge in state["edges"]:
            if edge["from_id"] == matched_entity["id"]:
                target = next((e for e in state["entities"] if e["id"] == edge["to_id"]), None)
                if target:
                    conns.append(f"{edge['label']} → {target['name']} (conf: {edge['confidence']})")
            elif edge["to_id"] == matched_entity["id"]:
                source = next((e for e in state["entities"] if e["id"] == edge["from_id"]), None)
                if source:
                    conns.append(f"Target of {edge['label']} ← {source['name']} (conf: {edge['confidence']})")
                    
        conn_text = "\n".join([f"  • {c}" for c in conns[:4]]) if conns else "  • No immediate 1-hop links in active graph."
        
        response = f"""**[Skill: intel_query | Neptune Serverless Traversal (depth=2)]**

**Entity Dossier:** {matched_entity['name']} ({matched_entity['type'].upper()})
• **Confidence Score:** {matched_entity['confidence']}
• **Aliases:** {', '.join(matched_entity.get('aliases', [])) or 'None recorded'}
• **Last Seen:** {matched_entity.get('last_seen', 'Recent')}
• **Source URL:** {matched_entity.get('source_url', 'Classified / Internal')}

**Key Graph Relationships:**
{conn_text}

**Analyst Assessment:**
{matched_entity.get('notes', 'Entity flagged under active observation.')}"""
        return response

    # Default analyst answer
    return f"""**[Agartha Intelligence Agent | OpenClaw Gateway]**

Command acknowledged. Current platform telemetry:
• **Active Alerts:** {len(state['alerts'])} ({sum(1 for a in state['alerts'] if a['severity'] == 'high')} 🔴 High priority)
• **Knowledge Graph:** {len(state['entities'])} entities, {len(state['edges'])} verified relationships
• **Latest Intel:** "{state['intel'][0]['title'] if state['intel'] else 'None'}"

You may ask:
• *"What do we know about Viktor Vance?"*
• *"How is Viktor Vance connected to Titan Logistics?"*
• *"Show high-priority alerts"*
• *"Run playbook: Isolate infected endpoint"*
• *"Check pipeline and feed status"*"""

# HTTP Request Handler

class AgarthaDemoHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _send_json(self, data, status_code=200):
        body = json.dumps(data, indent=2).encode('utf-8')
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == '/v1/health':
            self._send_json({"status": "healthy", "service": "agartha-local-demo", "version": "1.0.0"})
            return

        if path == '/v1/ontology/graph':
            self._send_json({"nodes": state["entities"], "edges": state["edges"]})
            return

        if path == '/v1/alerts':
            self._send_json({"alerts": state["alerts"]})
            return

        if path == '/v1/intel/recent':
            self._send_json({"intel": state["intel"]})
            return

        if path == '/v1/pipeline/samples':
            self._send_json({"samples": SAMPLE_BULLETINS})
            return

        if path == '/v1/watchlists':
            self._send_json({"watchlists": WATCHLISTS})
            return

        if path == '/v1/telemetry/logs':
            self._send_json({"logs": state["logs"][:25]})
            return

        # Serve static web files
        super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get('Content-Length', 0))
        raw_body = self.rfile.read(length).decode('utf-8') if length > 0 else '{}'
        
        try:
            payload = json.loads(raw_body)
        except Exception:
            payload = {}

        if path == '/v1/pipeline/ingest':
            result = run_pipeline_simulation(payload)
            self._send_json(result)
            return

        if path == '/v1/agent/chat':
            user_message = payload.get("message", "")
            agent_reply = handle_agent_chat(user_message)
            self._send_json({"reply": agent_reply, "timestamp": datetime.now(timezone.utc).isoformat()})
            return

        if path.startswith('/v1/alerts/') and path.endswith('/ack'):
            parts = path.split('/')
            if len(parts) >= 4:
                alt_id = parts[3]
                for a in state["alerts"]:
                    if a["id"] == alt_id:
                        a["status"] = "acknowledged"
                        state["logs"].insert(0, {
                            "time": datetime.now().strftime("%H:%M:%S"),
                            "type": "ALERT",
                            "msg": f"Operator acknowledged alert {alt_id}: {a['title'][:30]}..."
                        })
                        self._send_json({"status": "success", "alert": a})
                        return
            self._send_json({"error": "Alert not found"}, 404)
            return

        if path == '/v1/playbooks/run':
            pb_name = payload.get("playbook", "Isolate Endpoint & Sever C2")
            now_str = datetime.now().strftime("%H:%M:%S")
            state["logs"].insert(0, {
                "time": now_str,
                "type": "PLAYBOOK",
                "msg": f"Playbook '{pb_name}' completed. Network isolation rules activated, credentials flushed."
            })
            self._send_json({
                "status": "completed",
                "playbook": pb_name,
                "steps": [
                    "Isolate target IP & subnet at perimeter firewall",
                    "Invalidate Cognito active JWT session tokens",
                    "Trigger forensic memory capture to s3://agartha-forensics",
                    "Notify On-Call Operator via Telegram & SNS"
                ]
            })
            return

        if path == '/v1/ontology/query':
            q = payload.get("query", "").lower()
            matching_nodes = [n for n in state["entities"] if q in n["name"].lower() or any(q in a.lower() for a in n.get("aliases", []))]
            self._send_json({"nodes": matching_nodes, "count": len(matching_nodes)})
            return

        self._send_json({"error": "Not Found"}, 404)


def main():
    os.makedirs(STATIC_DIR, exist_ok=True)
    server_address = ('', PORT)
    httpd = HTTPServer(server_address, AgarthaDemoHandler)
    print(f"Agartha / OpenClaw Cloud Local Demo Server running at http://localhost:{PORT}")
    print("Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping demo server.")
        httpd.server_close()


if __name__ == '__main__':
    main()
