package shop;

public final class BillingService {
    private static final int FEE_CENTS = 35;
    private static final int FREE_FROM = 500;

    public Invoice quote(Order order) {
        int goods = order.goods();
        int delivery = goods >= FREE_FROM ? 0 : FEE_CENTS;
        return new Invoice(goods, delivery);
    }

    public Posting capture(Order order, Invoice invoice) {
        String id = order.number() + "/sale";
        return new Posting(order.number(), id, invoice.total());
    }
}
