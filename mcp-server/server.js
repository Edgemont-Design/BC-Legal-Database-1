/**
 * BC Legal Database — MCP Server
 *
 * Exposes the following tools to AI agents (Claude, etc.):
 *   - search_caselaw        keyword search decisions
 *   - semantic_search       vector/AI search decisions
 *   - get_decision          retrieve full decision text
 *   - search_statutes       search BC and federal statutes
 *   - list_jurisdictions    list available courts/jurisdictions
 *
 * Connect via stdio (for Claude Desktop) or HTTP SSE (for web agents).
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

const API_BASE = process.env.API_BASE_URL ?? "http://localhost:8000";

async function apiFetch(path, params = {}) {
  const url = new URL(`${API_BASE}${path}`);
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  });
  const res = await fetch(url.toString());
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API error ${res.status}: ${body}`);
  }
  return res.json();
}

const TOOLS = [
  {
    name: "search_caselaw",
    description:
      "Search Supreme Court of Canada and BC court decisions by keyword. " +
      "Returns matching cases with citation, date, court, summary, and key judges. " +
      "Use this for finding cases about a specific legal topic or keyword.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Search query — keywords or phrases" },
        jurisdiction: {
          type: "string",
          enum: ["scc", "bcca", "bcsc", "bcpc"],
          description: "Limit to a specific court (optional)",
        },
        date_from: { type: "string", description: "Start date YYYY-MM-DD (optional)" },
        date_to:   { type: "string", description: "End date YYYY-MM-DD (optional)" },
        limit:     { type: "integer", minimum: 1, maximum: 50, default: 10 },
        offset:    { type: "integer", minimum: 0, default: 0 },
      },
      required: ["query"],
    },
  },
  {
    name: "semantic_search",
    description:
      "AI-powered semantic search of court decisions. Finds cases that are conceptually " +
      "related to a natural language question, even if exact keywords don't appear. " +
      "Best for questions like 'cases about wrongful dismissal during probation' or " +
      "'decisions interpreting section 7 of the Charter'.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Natural language question or legal concept" },
        jurisdiction: {
          type: "string",
          enum: ["scc", "bcca", "bcsc", "bcpc"],
          description: "Limit to a specific court (optional)",
        },
        limit: { type: "integer", minimum: 1, maximum: 20, default: 5 },
      },
      required: ["query"],
    },
  },
  {
    name: "get_decision",
    description:
      "Retrieve the full text and complete metadata of a specific decision by its database ID. " +
      "Use the ID returned by search_caselaw or semantic_search.",
    inputSchema: {
      type: "object",
      properties: {
        decision_id: { type: "integer", description: "Decision ID from the database" },
      },
      required: ["decision_id"],
    },
  },
  {
    name: "search_statutes",
    description:
      "Search BC provincial statutes, regulations, and federal statutes by keyword. " +
      "Returns matching acts with title, chapter reference, and current-to date.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Statute or topic keywords" },
        jurisdiction: {
          type: "string",
          enum: ["BC", "CA"],
          description: "BC (provincial) or CA (federal) — optional",
        },
        limit: { type: "integer", minimum: 1, maximum: 50, default: 10 },
      },
      required: ["query"],
    },
  },
  {
    name: "list_jurisdictions",
    description:
      "List all courts and jurisdictions in the database with their decision counts. " +
      "Useful for understanding what data is available before searching.",
    inputSchema: {
      type: "object",
      properties: {},
      required: [],
    },
  },
];

const server = new Server(
  { name: "bc-legal-database", version: "0.1.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: TOOLS }));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  try {
    let data;

    if (name === "search_caselaw") {
      data = await apiFetch("/v1/decisions/search", {
        q:            args.query,
        jurisdiction: args.jurisdiction,
        date_from:    args.date_from,
        date_to:      args.date_to,
        limit:        args.limit ?? 10,
        offset:       args.offset ?? 0,
      });
    } else if (name === "semantic_search") {
      data = await apiFetch("/v1/decisions/semantic-search", {
        q:            args.query,
        jurisdiction: args.jurisdiction,
        limit:        args.limit ?? 5,
      });
    } else if (name === "get_decision") {
      data = await apiFetch(`/v1/decisions/${args.decision_id}`);
    } else if (name === "search_statutes") {
      data = await apiFetch("/v1/statutes/search", {
        q:            args.query,
        jurisdiction: args.jurisdiction,
        limit:        args.limit ?? 10,
      });
    } else if (name === "list_jurisdictions") {
      data = await apiFetch("/v1/jurisdictions/");
    } else {
      throw new Error(`Unknown tool: ${name}`);
    }

    return {
      content: [{ type: "text", text: JSON.stringify(data, null, 2) }],
    };
  } catch (err) {
    return {
      content: [{ type: "text", text: `Error: ${err.message}` }],
      isError: true,
    };
  }
});

const transport = new StdioServerTransport();
await server.connect(transport);
console.error("BC Legal Database MCP server running on stdio");
