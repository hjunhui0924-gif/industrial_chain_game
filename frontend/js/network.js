import { createThreeNetworkChart } from "../src/three-map";

// Keep the renderer contract used by main.js while the map is rendered as a
// low-poly 2.5D world.
export function createNetworkChart(element, onClick) {
  return createThreeNetworkChart(element, onClick);
}
