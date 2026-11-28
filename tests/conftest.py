"""Do not allow skipped/xfail tests to give a green release gate."""
def pytest_sessionfinish(session, exitstatus):
    reporter=session.config.pluginmanager.get_plugin('terminalreporter')
    if reporter and any(reporter.stats.get(key) for key in ('skipped','xfailed','xpassed')):
        session.exitstatus=1
