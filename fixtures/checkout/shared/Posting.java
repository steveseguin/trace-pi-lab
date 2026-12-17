package shop;

// Positive values collect money. Negative values return money to the customer.
public record Posting(String order, String id, int cents) {}
