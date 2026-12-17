package shop;

import java.util.Map;

// deliveryId is unique for each delivery attempt.
public record Envelope(String deliveryId, Map<String, String> attributes) {}
