import AppShell from '../components/AppShell'
import Preferences from '../components/Preferences'

export default function PreferencesPage() {
  return (
    <AppShell
      title="Preferences"
      subtitle="Set your default stock exchange and historical analysis period used across the workspace."
    >
      <div className="max-w-xl">
        <Preferences />
      </div>
    </AppShell>
  )
}
