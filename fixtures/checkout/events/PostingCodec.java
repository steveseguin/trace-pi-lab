package shop;

import java.util.Map;
import java.util.HashMap;

public final class PostingCodec {
    static Map<String, String> encode(Posting p, boolean legacy) {
        var map = new HashMap<String, String>();
        map.put("ref", p.order());
        map.put("transaction", p.id());
        if (legacy) {
            map.put("type", p.cents() < 0 ? "CREDIT" : "SALE");
            map.put("amount", Integer.toString(Math.abs(p.cents())));
        } else {
            map.put("minorUnits", Integer.toString(p.cents()));
        }
        return Map.copyOf(map);
    }

    public static Posting decode(Envelope envelope) {
        var map = envelope.attributes();
        int amount;
        if (map.containsKey("minorUnits")) {
            amount = Integer.parseInt(map.get("minorUnits"));
        } else {
            int magnitude = Integer.parseInt(map.getOrDefault("amount", "0"));
            amount = "CREDIT".equals(map.get("type")) ? -magnitude : magnitude;
        }
        return new Posting(map.get("ref"), map.get("transaction"), amount);
    }
}
