import { use, init } from "echarts/core";
import { LineChart } from "echarts/charts";
import { GridComponent, LegendComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

use([LineChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

export function createTrendChart(element) {
  // The trend drawer is hidden on first paint. Initialising ECharts against a
  // zero-sized element emits a warning and leaves a chart that may not resize
  // correctly after the drawer opens, so create it only when it has a box.
  let chart = null;
  const ensureChart = () => {
    if (!chart && element.clientWidth > 0 && element.clientHeight > 0) chart = init(element);
    return chart;
  };
  return {
    render(history) {
      const instance = ensureChart();
      if (!instance) return;
      instance.setOption({
        backgroundColor: "transparent",
        grid: { left: 60, right: 70, top: 42, bottom: 28 },
        tooltip: {
          trigger: "axis",
          backgroundColor: "rgba(21, 31, 56, 0.96)",
          borderColor: "rgba(120, 150, 220, 0.4)",
          textStyle: { color: "#dbe4f5" },
        },
        legend: { textStyle: { color: "#8b99b8" } },
        xAxis: {
          type: "category",
          data: history.days,
          axisLine: { lineStyle: { color: "rgba(120, 150, 220, 0.35)" } },
          axisLabel: { color: "#8b99b8" },
        },
        yAxis: [
          {
            type: "value",
            name: "价格/需求",
            splitLine: { lineStyle: { color: "rgba(120, 150, 220, 0.12)" } },
            axisLabel: { color: "#8b99b8" },
          },
          {
            type: "value",
            name: "现金",
            splitLine: { show: false },
            axisLabel: {
              color: "#8b99b8",
              formatter: (value) => (Math.abs(value) >= 1e8 ? `${(value / 1e8).toFixed(0)}亿` : value),
            },
          },
        ],
        series: [
          {
            name: "芯片现货价",
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 7,
            lineStyle: { width: 3, color: "#4ea1ff" },
            itemStyle: { color: "#4ea1ff" },
            areaStyle: { color: "rgba(78, 161, 255, 0.14)" },
            data: history.chipSpotPrice,
          },
          {
            name: "终端需求",
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 7,
            lineStyle: { width: 3, color: "#35d0ba" },
            itemStyle: { color: "#35d0ba" },
            areaStyle: { color: "rgba(53, 208, 186, 0.12)" },
            data: history.chipDemand,
          },
          {
            name: "龙头公司现金",
            type: "line",
            yAxisIndex: 1,
            smooth: true,
            symbol: "circle",
            symbolSize: 7,
            lineStyle: { width: 3, color: "#f0b34d" },
            itemStyle: { color: "#f0b34d" },
            data: history.leaderCash,
          },
        ],
      });
    },
    resize() {
      chart?.resize();
    },
  };
}
