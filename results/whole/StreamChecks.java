import java.io.*;
import java.nio.charset.*;
import java.util.*;
import org.apache.commons.exec.LogOutputStream;
import org.apache.commons.exec.StreamPumper;

// Lab-only, no processes launched. Compare against Java's line reader and byte writer.
public class StreamChecks {
    static final class Recorder extends LogOutputStream {
        final List<String> lines = new ArrayList<>();
        Recorder(Charset charset) { super(999, charset); }
        protected void processLine(String s, int level) { lines.add(s); }
    }

    static void check(String label, String data, Charset cs, boolean bulk, boolean expectDifference) throws Exception {
        List<String> expected = new BufferedReader(new StringReader(data)).lines().toList();
        Recorder out = new Recorder(cs);
        byte[] bytes = data.getBytes(cs);
        if (bulk) out.write(bytes);
        else for (byte b : bytes) out.write(b);
        out.close();
        System.out.println(label+" expected "+expected+", got "+out.lines);
        if (out.lines.equals(expected) == expectDifference) throw new AssertionError(label);
    }

    public static void main(String[] args) throws Exception {
        check("UTF8 control", "a\nb\n", StandardCharsets.UTF_8,true,false);
        check("CRLF control","a\r\nb\r\n",StandardCharsets.UTF_8,true,false);
        check("UTF16LE","a\nb\n",StandardCharsets.UTF_16LE,true,true);
        check("repeated CR","a\r\rb",StandardCharsets.UTF_8,true,true);
        check("mixed byte control","a\rb\nc",StandardCharsets.UTF_8,false,false);
        check("mixed bulk","a\rb\nc",StandardCharsets.UTF_8,true,true);
        for (OutputStream stream : List.of(new ByteArrayOutputStream(),new Recorder(StandardCharsets.UTF_8))) {
            boolean rejected=false;
            try { stream.write(new byte[1],0,-1); }
            catch(IndexOutOfBoundsException e) { rejected=true; }
            System.out.println(stream.getClass().getSimpleName()+" negative length rejected "+rejected);
            if(rejected == (stream instanceof Recorder)) throw new AssertionError();
        }
        for (boolean fail : List.of(false,true)) {
            OutputStream destination = new ByteArrayOutputStream() {
                public void close() { if (fail) throw new IllegalStateException("test close failure"); }
            };
            StreamPumper p = new StreamPumper(new ByteArrayInputStream(new byte[]{1}),destination,true);
            try { p.run(); } catch(IllegalStateException e) { if (!fail) throw e; }
            System.out.println("close exception "+fail+", isFinished after run exits "+p.isFinished());
            if (p.isFinished()==fail) throw new AssertionError();
        }
    }
}
