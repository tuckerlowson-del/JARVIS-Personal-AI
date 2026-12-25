import { DurableObject } from "cloudflare:workers";

export interface Env {
  RELAY_ROOM: DurableObjectNamespace<RelayRoom>;
}

const DEVICE_ID = /^[A-Za-z0-9_-]{16,64}$/;
const MAX_FRAME_BYTES = 1_048_576;

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === "/health" && request.method === "GET") {
      return Response.json({ status: "online", service: "jarvis-relay", protocol_version: 1 });
    }
    const match = url.pathname.match(/^\/v1\/relay\/([^/]+)\/(host|phone)$/);
    if (!match || request.method !== "GET") {
      return Response.json({ error: "not_found" }, { status: 404 });
    }
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return Response.json({ error: "websocket_required" }, { status: 426 });
    }
    const [, deviceId, role] = match;
    if (!DEVICE_ID.test(deviceId)) {
      return Response.json({ error: "invalid_device_id" }, { status: 400 });
    }
    const id = env.RELAY_ROOM.idFromName(deviceId);
    return env.RELAY_ROOM.get(id).fetch(new Request(request, { headers: { ...Object.fromEntries(request.headers), "x-jarvis-role": role } }));
  },
};

export class RelayRoom extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
  }

  async fetch(request: Request): Promise<Response> {
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return new Response("WebSocket required", { status: 426 });
    }
    const role = request.headers.get("x-jarvis-role");
    if (role !== "host" && role !== "phone") {
      return new Response("Invalid relay role", { status: 400 });
    }
    const active = this.ctx.getWebSockets(role);
    if (active.length) {
      return new Response("A connection for this role already exists", { status: 409 });
    }
    const pair = new WebSocketPair();
    const client = pair[0];
    const server = pair[1];
    this.ctx.acceptWebSocket(server, [role]);
    const peers = this.ctx.getWebSockets(role === "host" ? "phone" : "host");
    if (role === "phone") {
      server.send(JSON.stringify({ type: peers.length ? "relay.peer_ready" : "relay.waiting" }));
    } else if (peers.length) {
      for (const peer of peers) {
        if (peer.readyState === WebSocket.OPEN) peer.send(JSON.stringify({ type: "relay.peer_ready" }));
      }
    }
    return new Response(null, { status: 101, webSocket: client });
  }

  webSocketMessage(sender: WebSocket, message: string | ArrayBuffer): void {
    const size = typeof message === "string" ? new TextEncoder().encode(message).byteLength : message.byteLength;
    if (size > MAX_FRAME_BYTES) {
      sender.close(1009, "Frame too large");
      return;
    }
    for (const peer of this.ctx.getWebSockets()) {
      if (peer !== sender && peer.readyState === WebSocket.OPEN) {
        try {
          peer.send(message);
        } catch {
          peer.close(1011, "Relay forwarding failed");
        }
      }
    }
  }

  webSocketClose(sender: WebSocket, code: number, reason: string, wasClean: boolean): void {
    try {
      sender.close(code, reason);
    } catch {
      // The socket has already closed.
    }
    if (!wasClean) {
      for (const peer of this.ctx.getWebSockets()) {
        if (peer !== sender) peer.close(1012, "Peer disconnected; reconnect required");
      }
    }
  }

  webSocketError(sender: WebSocket): void {
    try {
      sender.close(1011, "Relay socket error");
    } catch {
      // The socket has already closed.
    }
  }
}
