"""SimReady Studio desktop pane (uncompiled ESM).

Imports exactly the three SDK specifiers allowed by R-065 and contributes the
route, sidebar nav row and status chip areas (ui-spec §6 S1-S4).
"""

import { register, ROUTES_AREA, SIDEBAR_NAV_AREA, STATUSBAR_AREAS } from "@hermes/plugin-sdk";
import { createElement } from "react";
import { createRoot } from "react/jsx-runtime";

const ROUTE_PATH = "/simready-studio";

export function setup(ctx) {
  register(ROUTES_AREA, [{ path: ROUTE_PATH, label: "SimReady" }]);
  register(SIDEBAR_NAV_AREA, [{ id: "simready-nav-row", label: "SimReady" }]);
  register(STATUSBAR_AREAS, [{ id: "simready-status-chip", label: "SimReady", order: 120 }]);
}
