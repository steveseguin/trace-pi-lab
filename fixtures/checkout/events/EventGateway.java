package shop;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class EventGateway {
    private int sequence = 0;

    public List<Envelope> dispatch(List<Posting> batch, DispatchOptions options) {
        var messages = new ArrayList<Envelope>();
        for (Posting p : batch) {
            var payload = PostingCodec.encode(p, options.legacy());
            messages.add(new Envelope("D" + sequence++, payload));
            if (options.redeliver()) {
                messages.add(new Envelope("D" + sequence++, payload));
            }
        }
        if (options.newestFirst()) Collections.reverse(messages);
        return messages;
    }
}
