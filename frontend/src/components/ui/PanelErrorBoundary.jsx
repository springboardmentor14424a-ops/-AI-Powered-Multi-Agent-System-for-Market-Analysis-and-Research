import { Component } from 'react'

export default class PanelErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || 'An unexpected rendering error occurred.',
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="nt-panel p-6 border-red-500/40 space-y-3">
          <h3 className="text-base font-semibold text-red-400">
            {this.props.label || 'Panel'} could not be displayed
          </h3>
          <p className="text-xs text-[var(--color-muted)]">{this.state.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: '' })}
            className="nt-btn text-xs"
          >
            Retry panel
          </button>
        </div>
      )
    }
    return this.props.children
  }
}
