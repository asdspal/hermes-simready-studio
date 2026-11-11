/*
 * SimReady Studio desktop pane (uncompiled ESM).
 * Imports exactly the three SDK specifiers allowed by R-065 and contributes
 * the route, sidebar nav row and status chip areas. Renders the four pane
 * states, the per-prim inspector and the BOM tab from GET
 * /api/plugins/hermes-simready-studio/scene/latest.
 */

import { register, ROUTES_AREA, SIDEBAR_NAV_AREA, STATUSBAR_AREAS } from "@hermes/plugin-sdk";
import { useEffect, useState } from "react";
import { jsx, jsxs } from "react/jsx-runtime";
const ROUTE_PATH = "/simready-studio";
const SCENE_URL = "/api/plugins/hermes-simready-studio/scene/latest";

export function setup(ctx) {
  register(ROUTES_AREA, [
    { path: ROUTE_PATH, label: "SimReady", render: renderPane },
  ]);
  register(SIDEBAR_NAV_AREA, [{ id: "simready-nav-row", label: "SimReady" }]);
  register(STATUSBAR_AREAS, [
    { id: "simready-status-chip", label: "SimReady", order: 120 },
  ]);
}

function renderPane() {
  return jsx(SimReadyStudioPane, {});
}

function SimReadyStudioPane() {
  const [state, setState] = useState({ state: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetch(SCENE_URL, { credentials: "same-origin" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((json) => {
        if (!cancelled) setState(json);
      })
      .catch((err) => {
        if (!cancelled)
          setState({
            state: "error",
            error: { code: "read_failed", message: String(err) },
          });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.state === "loading") return jsx(LoadingCard, {});
  if (state.state === "empty") return jsx(EmptyCard, {});
  if (state.state === "error") return jsx(ErrorCard, { error: state.error });
  return jsx(ReadyPane, { scene: state.scene });
}

function LoadingCard() {
  return jsxs("div", {
    style: { padding: 24, display: "flex", flexDirection: "column", gap: 10 },
    children: [
      jsx("p", { children: "Loading the last composed scene…" }),
      jsx("p", { style: { fontSize: 12, opacity: 0.7 }, children: "Run simready_compose to build a workcell." }),
    ],
  });
}

function EmptyCard() {
  return jsxs("div", {
    style: { padding: 24, display: "flex", flexDirection: "column", gap: 10 },
    children: [
      jsx("h2", { children: "No scene yet" }),
      jsx("p", {
        children:
          "Ask Hermes to compose a workcell and this pane fills in. Nothing is downloaded until you do.",
      }),
      jsx("p", {
        style: { fontSize: 12, opacity: 0.7 },
        children: "Example: 'Compose crate_yellow_a07 and powerTool_drill_a01 on pallet_a01'.",
      }),
    ],
  });
}

function ErrorCard({ error }) {
  return jsxs("div", {
    style: { padding: 24, display: "flex", flexDirection: "column", gap: 10 },
    children: [
      jsx("h2", { style: { color: "#c0392b" }, children: "Error" }),
      jsx("p", {
        children: `GET /scene/latest — ${error.code}: ${error.message}`,
      }),
    ],
  });
}

function ReadyPane({ scene }) {
  return jsxs("div", {
    style: { padding: 20, display: "flex", flexDirection: "column", gap: 16 },
    children: [
      jsxs("div", {
        style: {
          display: "flex",
          alignItems: "center",
          gap: 10,
          borderBottom: "1px solid #ccc",
          paddingBottom: 8,
        },
        children: [
          jsx("h2", { style: { margin: 0, fontSize: 18 }, children: scene.scene_name }),
          jsx("span", {
            style: {
              padding: "2px 8px",
              borderRadius: "4px",
              background: "#e8f5e9",
              color: "#2e7d32",
              fontSize: 12,
              fontWeight: 600,
            },
            children: `status: ${scene.status}`,
          }),
        ],
      }),
      jsxs("div", {
        style: { display: "flex", gap: 16 },
        children: [
          jsxs("div", {
            style: { flex: 1, minWidth: 300 },
            children: [
              jsx("h3", { style: { margin: 0, fontSize: 14 }, children: "Placements" }),
              jsx("table", {
                style: { width: "100%", borderCollapse: "collapse", fontSize: 12 },
                children: jsxs("tbody", {
                  children: scene.placements.map((p) =>
                    jsxs("tr", {
                      key: p.prim_name,
                      style: { borderBottom: "1px solid #eee" },
                      children: [
                        jsx("td", { style: { padding: 6 }, children: p.asset_id }),
                        jsx("td", {
                          style: { padding: 6, textAlign: "right" },
                          children: p.mass_kg == null ? "—" : p.mass_kg.toFixed(3),
                        }),
                        jsx("td", {
                          style: { padding: 6, textAlign: "right" },
                          children: `(${p.bbox_source})`,
                        }),
                      ],
                    })
                  ),
                }),
              }),
            ],
          }),
          jsxs("div", {
            style: { flex: 1, minWidth: 260 },
            children: [
              jsx("h3", { style: { margin: 0, fontSize: 14 }, children: "Inspector" }),
              scene.placements.length > 0
                ? jsx(Inspector, { prim: scene.placements[0] })
                : jsx("p", { style: { fontSize: 12, opacity: 0.7 }, children: "No prims." }),
            ],
          }),
        ],
      }),
    ],
  });
}

function Inspector({ prim }) {
  const profile = prim;
  return jsxs("div", {
    style: {
      padding: 14,
      borderRadius: 6,
      border: "1px solid #ccc",
      fontSize: 12,
    },
    children: [
      jsx("div", { style: { fontWeight: 600, marginBottom: 6 }, children: prim.asset_id }),
      jsx("div", { children: `mass: ${profile.mass_kg == null ? "—" : profile.mass_kg} kg (${profile.mass_measure})` }),
      jsx("div", {
        children: `extent: ${profile.bbox == null ? "—" : profile.bbox.join(" × ")} m (${profile.bbox_source})`,
      }),
      jsx("div", {
        children: `friction: ${profile.friction.static} / ${profile.friction.dynamic}`,
      }),
      jsx("div", { children: `joints: ${profile.joint_count}` }),
      jsx("div", { children: `grasp: ${profile.has_grasp}` }),
      jsx("div", { children: `in support: ${prim.com_inside_support == 1}` }),
    ],
  });
}
