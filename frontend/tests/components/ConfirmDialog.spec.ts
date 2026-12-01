import { describe, test, expect, afterEach, beforeAll, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ConfirmDialog from '@/components/ConfirmDialog.vue'

describe('ConfirmDialog.vue', () => {
  beforeAll(() => {
    // ResizeObserver used by headlessui Dialog is not implemented in jsdom.
    vi.stubGlobal(
      'ResizeObserver',
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      }
    )
  })
  afterEach(() => {
    document.body.innerHTML = ''
  })
  function mountDialog(show: boolean, busy = false) {
    return mount(ConfirmDialog, {
      props: { show: show, title: 'Do something', confirmLabel: 'Do it', busy: busy },
      slots: { default: '<p id="message">Are you sure?</p>' },
      attachTo: document.body
    })
  }
  test('hidden dialog', async () => {
    mountDialog(false)
    await flushPromises()
    expect(document.querySelector('#message')).toBeNull()
  })
  test('display dialog with title, message and buttons', async () => {
    mountDialog(true)
    await flushPromises()
    expect(document.querySelector('h3')?.textContent).toBe('Do something')
    expect(document.querySelector('#message')?.textContent).toBe('Are you sure?')
    expect(document.querySelector('button.confirm-button')?.textContent?.trim()).toBe('Do it')
    expect(document.querySelector('button.close-button')?.textContent?.trim()).toBe('Close')
  })
  test('emit confirm and close events', async () => {
    const wrapper = mountDialog(true)
    await flushPromises()
    ;(document.querySelector('button.confirm-button') as HTMLButtonElement).click()
    ;(document.querySelector('button.close-button') as HTMLButtonElement).click()
    expect(wrapper.emitted('confirm')).toHaveLength(1)
    expect(wrapper.emitted('close')).toHaveLength(1)
  })
  test('disable confirm button when busy', async () => {
    mountDialog(true, true)
    await flushPromises()
    expect((document.querySelector('button.confirm-button') as HTMLButtonElement).disabled).toBe(
      true
    )
  })
})
