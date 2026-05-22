export function connectGameSocket(apiOrigin, gameId, onMessage) {
  const socketUrl = new URL(`/ws/game/${gameId}`, apiOrigin);
  socketUrl.protocol = socketUrl.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(socketUrl.toString());
  socket.addEventListener("message", (event) => {
    const payload = JSON.parse(event.data);
    onMessage?.(payload);
  });
  return socket;
}
