package shop;

public final class ReturnService {
    public Posting cancel(Order order, Invoice invoice) {
        return credit(order, "void", invoice.total());
    }

    public Posting returnOne(Order order) {
        return credit(order, "return", order.price());
    }

    private Posting credit(Order order, String reason, int amount) {
        String id = order.number() + "/" + reason;
        return new Posting(order.number(), id, -amount);
    }
}
