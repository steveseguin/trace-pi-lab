package org.apache.maven.plugins.clean;

import java.lang.reflect.*;
import org.apache.maven.execution.*;

// Exercise the plugin's own invocation handler with Maven's ExecutionListener API.
public class ListenerChecks {
    static ExecutionListener wrap(ExecutionListener delegate) {
        return (ExecutionListener) Proxy.newProxyInstance(
            ExecutionListener.class.getClassLoader(), new Class<?>[]{ExecutionListener.class},
            new Cleaner.SpyInvocationHandler(delegate));
    }

    public static void main(String[] args) {
        RuntimeException signal = new IllegalStateException("control");
        ExecutionListener delegate = new AbstractExecutionListener() {
            @Override public void projectStarted(ExecutionEvent e) { throw signal; }
        };
        try {
            delegate.projectStarted(null);
            throw new AssertionError();
        } catch (RuntimeException e) {
            if (e != signal) throw e;
            System.out.println("Direct callback throws original IllegalStateException");
        }
        try {
            wrap(delegate).projectStarted(null);
            throw new AssertionError();
        } catch (UndeclaredThrowableException e) {
            if (!(e.getCause() instanceof InvocationTargetException)
                    || e.getCause().getCause() != signal) throw e;
            System.out.println("Proxy wraps original in UndeclaredThrowableException and InvocationTargetException");
        }
        ExecutionListener noListener = wrap(null);
        noListener.projectStarted(null);
        System.out.println("Null delegate accepts a void callback");
        try {
            noListener.hashCode();
            throw new AssertionError();
        } catch (NullPointerException e) {
            System.out.println("Null delegate hashCode throws NullPointerException");
        }
        String actual = new Fileset().toString();
        if (!actual.startsWith("file set: ")) throw new AssertionError(actual);
        System.out.println("Fileset documented prefix 'file-set: ', observed '" + actual + "'");
    }
}
