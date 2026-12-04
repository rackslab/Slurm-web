import { describe, test, expect, afterEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import HelpPopover from '@/components/HelpPopover.vue'

function rect(left: number, top: number, width: number, height: number): DOMRect {
  return {
    left: left,
    top: top,
    right: left + width,
    bottom: top + height,
    width: width,
    height: height,
    x: left,
    y: top,
    toJSON: () => ({})
  }
}

/* Mount the popover with its button at the given horizontal position, and return
 * its panel once opened. */
async function openAt(buttonLeft: number) {
  const wrapper = mount(HelpPopover, {
    props: { label: 'Max cycle', help: 'Longest backfill cycle.' },
    attachTo: document.body
  })
  vi.spyOn(wrapper.get('button').element, 'getBoundingClientRect').mockReturnValue(
    rect(buttonLeft, 100, 16, 16)
  )
  await wrapper.get('button').trigger('click')
  const panel = document.body.querySelector<HTMLElement>('.fixed.w-72')
  expect(panel).not.toBeNull()
  return { wrapper, panel: panel! }
}

describe('HelpPopover.vue', () => {
  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
  })
  test('show label and help on click', async () => {
    const { wrapper, panel } = await openAt(500)
    expect(panel.textContent).toContain('Max cycle')
    expect(panel.textContent).toContain('Longest backfill cycle.')
    // Centered below the button
    expect(panel.style.left).toBe(`${500 + 8 - 144}px`)
    expect(panel.style.top).toBe('124px')
    wrapper.unmount()
  })
  test('keep panel on the right of left menu', async () => {
    const menu = document.createElement('div')
    menu.setAttribute('data-main-menu', '')
    vi.spyOn(menu, 'getBoundingClientRect').mockReturnValue(rect(0, 0, 288, 768))
    document.body.appendChild(menu)
    const { wrapper, panel } = await openAt(300)
    expect(panel.style.left).toBe('296px')
    wrapper.unmount()
  })
  test('ignore hidden left menu', async () => {
    const menu = document.createElement('div')
    menu.setAttribute('data-main-menu', '')
    vi.spyOn(menu, 'getBoundingClientRect').mockReturnValue(rect(0, 0, 0, 0))
    document.body.appendChild(menu)
    const { wrapper, panel } = await openAt(10)
    expect(panel.style.left).toBe('8px')
    wrapper.unmount()
  })
  test('release button focus when closed with a click outside', async () => {
    const { wrapper } = await openAt(500)
    const button = wrapper.get('button').element as HTMLButtonElement
    button.focus()
    document.body.click()
    expect(document.activeElement).not.toBe(button)
    wrapper.unmount()
  })
  test('keep button focus on click inside panel', async () => {
    const { wrapper, panel } = await openAt(500)
    const button = wrapper.get('button').element as HTMLButtonElement
    button.focus()
    panel.click()
    expect(document.activeElement).toBe(button)
    wrapper.unmount()
  })
  test('keep panel inside viewport right edge', async () => {
    const { wrapper, panel } = await openAt(window.innerWidth - 20)
    expect(panel.style.left).toBe(`${window.innerWidth - 288 - 8}px`)
    wrapper.unmount()
  })
})
