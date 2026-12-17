package shop;

import java.util.ArrayList;
import java.util.List;

public final class CheckoutWorkflow {
    private final BillingService billing = new BillingService();
    private final ReturnService adjustments = new ReturnService();
    private final EventGateway gateway = new EventGateway();
    private final AccountView account = new AccountView();

    public int process(Order order, DispatchOptions options) {
        if (order.empty()) return 0;

        var amount = billing.quote(order);
        List<Posting> outgoing = new ArrayList<>();
        outgoing.add(billing.capture(order, amount));
        if (options.cancelled()) {
            outgoing.add(adjustments.cancel(order, amount));
        } else if (options.returned()) {
            outgoing.add(adjustments.returnOne(order));
        }

        for (Envelope envelope : gateway.dispatch(outgoing, options)) {
            account.accept(envelope);
        }
        return account.netCents(order.number());
    }
}
