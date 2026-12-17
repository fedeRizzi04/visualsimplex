// Minimal element helper.
//
// Everything user-supplied reaches the page as a text node, never as markup, so a variable named `<script>` is shown
// and not executed.

type Child = Node | string | null | false

interface ElementOptions {
  class?: string
  text?: string
  title?: string
  onClick?: () => void
}

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  options: ElementOptions = {},
  children: Child[] = [],
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag)
  if (options.class) element.className = options.class
  if (options.text !== undefined) element.textContent = options.text
  if (options.title) element.title = options.title
  if (options.onClick) element.addEventListener('click', options.onClick)
  appendChildren(element, children)
  return element
}

/** `el` for SVG, whose elements only exist in their own namespace; every option is a plain attribute there. */
export function svg<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attributes: Record<string, string | number> = {},
  children: Child[] = [],
): SVGElementTagNameMap[K] {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, String(value))
  appendChildren(element, children)
  return element
}

function appendChildren(element: Element, children: Child[]): void {
  for (const child of children) {
    if (child === null || child === false) continue
    element.append(typeof child === 'string' ? document.createTextNode(child) : child)
  }
}

export function replaceChildren(host: HTMLElement, ...children: Child[]): void {
  host.replaceChildren(...children.filter((child): child is Node | string => child !== null && child !== false))
}

export function classes(...names: (string | false | null | undefined)[]): string {
  return names.filter(Boolean).join(' ')
}
