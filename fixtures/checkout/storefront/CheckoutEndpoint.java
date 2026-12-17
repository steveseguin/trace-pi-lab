package shop;

/** The storefront displays the net amount collected on a single order.
 * Input domain: units 0..9, unitPrice 0..500 cents, scenario 0..31. All combinations are valid.
 * An empty cart never charges. Otherwise charge all units and a 35 cent dispatch fee.
 * Subtotals of at least 500 cents waive the fee. Cancellation before dispatch reverses
 * the entire order. A return after dispatch refunds one unit, keeping the original fee.
 * If cancellation and return are both requested, cancellation wins.
 * Scenario is a sum of independent flags:
 * 1 cancel, 2 return one, 4 retry delivery, 8 reverse notification order, 16 legacy format.
 * Delivery order, retries and wire format must never affect the result.
 */
public final class CheckoutEndpoint {
    public static int submit(int units, int unitPrice, int scenario) {
        Order order = new Order("O-720", units, unitPrice);
        var flags = new DispatchOptions(scenario);
        return new CheckoutWorkflow().process(order, flags);
    }
}
