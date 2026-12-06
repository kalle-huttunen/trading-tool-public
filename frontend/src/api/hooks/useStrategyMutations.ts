import { useMutation, useQueryClient } from "@tanstack/react-query";
import { postHaltStrategy, postUnhaltStrategy } from "../strategies";

function _invalidate(
  client: ReturnType<typeof useQueryClient>,
  name: string,
): void {
  client.invalidateQueries({ queryKey: ["strategies"] });
  client.invalidateQueries({ queryKey: ["strategies", name] });
  client.invalidateQueries({ queryKey: ["dashboard", "summary"] });
}

export function useHaltStrategy(name: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { reason: string; by: string }) =>
      postHaltStrategy(name, body),
    onSuccess: () => _invalidate(client, name),
  });
}

export function useUnhaltStrategy(name: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { by: string }) => postUnhaltStrategy(name, body),
    onSuccess: () => _invalidate(client, name),
  });
}
