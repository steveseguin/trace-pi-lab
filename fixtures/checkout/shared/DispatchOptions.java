package shop;

public record DispatchOptions(int flags) {
    public boolean cancelled() { return (flags & 1) != 0; }
    public boolean returned() { return (flags & 2) != 0; }
    public boolean redeliver() { return (flags & 4) != 0; }
    public boolean newestFirst() { return (flags & 8) != 0; }
    public boolean legacy() { return (flags & 16) != 0; }
}
