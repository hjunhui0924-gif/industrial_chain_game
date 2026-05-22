export function createTrendChart(element) {
  const chart = echarts.init(element);
  return {
    render(history) {
      chart.setOption({
        backgroundColor: "transparent",
        grid: { left: 38, right: 26, top: 42, bottom: 28 },
        tooltip: {
          trigger: "axis",
          backgroundColor: "rgba(255, 251, 243, 0.96)",
          borderColor: "#c9d7bc",
          textStyle: { color: "#425145" },
        },
        legend: { textStyle: { color: "#667863" } },
        xAxis: {
          type: "category",
          data: history.days,
          axisLine: { lineStyle: { color: "#b6c39d" } },
          axisLabel: { color: "#7d8c73" },
        },
        yAxis: [
          {
            type: "value",
            name: "价格/需求",
            splitLine: { lineStyle: { color: "rgba(170, 192, 143, 0.22)" } },
            axisLabel: { color: "#7d8c73" },
          },
          {
            type: "value",
            name: "现金",
            splitLine: { show: false },
            axisLabel: { color: "#7d8c73" },
          },
        ],
        series: [
          {
            name: "芯片现货价",
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 3, color: "#5a95d1" },
            itemStyle: { color: "#5a95d1" },
            areaStyle: { color: "rgba(90, 149, 209, 0.15)" },
            data: history.chipSpotPrice,
          },
          {
            name: "芯片需求",
            type: "line",
            smooth: true,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 3, color: "#7fb36b" },
            itemStyle: { color: "#7fb36b" },
            areaStyle: { color: "rgba(127, 179, 107, 0.12)" },
            data: history.chipDemand,
          },
          {
            name: "龙头公司现金",
            type: "line",
            yAxisIndex: 1,
            smooth: true,
            symbol: "circle",
            symbolSize: 8,
            lineStyle: { width: 3, color: "#df9e5c" },
            itemStyle: { color: "#df9e5c" },
            data: history.leaderCash,
          },
        ],
      });
    },
    resize() {
      chart.resize();
    },
  };
}
