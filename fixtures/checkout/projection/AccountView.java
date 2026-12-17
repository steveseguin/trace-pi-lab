package shop;

import java.util.Map;
import java.util.HashMap;
import java.util.Set;
import java.util.HashSet;

public final class AccountView {
    private final Map<String, Integer> balances = new HashMap<>();
    private final Set<String> posted = new HashSet<>();

    public void accept(Envelope notification) {
        Posting change = PostingCodec.decode(notification);
        String key = change.id();
        if (!posted.add(key)) return;
        int before = balances.getOrDefault(change.order(), 0);
        int after = before + change.cents();
        balances.put(change.order(), after);
    }

    public int netCents(String orderNumber) {
        return balances.getOrDefault(orderNumber, 0);
    }
}
