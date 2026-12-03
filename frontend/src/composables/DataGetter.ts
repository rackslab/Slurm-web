/*
 * Copyright (c) 2023-2024 Rackslab
 *
 * This file is part of Slurm-web.
 *
 * SPDX-License-Identifier: MIT
 */

import { ref, onMounted } from 'vue'
import type { Ref } from 'vue'
import {
  AuthenticationError,
  PermissionError,
  CanceledRequestError
} from '@/composables/HTTPErrors'
import {
  useGatewayAPI,
  requestClusterAPI,
  type GatewayGenericAPIKey,
  type GatewayAnyClusterApiKey,
  type GatewayClusterAPIParam
} from '@/composables/GatewayAPI'
import { useRuntimeStore } from '@/stores/runtime'
import { useErrorsHandler } from '@/composables/ErrorsHandler'

export function useGatewayDataGetter<Type>(
  callback: GatewayGenericAPIKey,
  customErrorHandler?: (error: Error) => void
) {
  const data: Ref<Type | undefined> = ref()
  const unable: Ref<boolean> = ref(false)
  const loaded: Ref<boolean> = ref(false)
  const gateway = useGatewayAPI()
  const runtime = useRuntimeStore()
  const { reportAuthenticationError, reportPermissionError } = useErrorsHandler()

  function defaultErrorHandler(error: Error) {
    runtime.reportError(`Server error: ${error.message}`)
    unable.value = true
  }

  async function get() {
    try {
      unable.value = false
      data.value = (await gateway[callback]()) as Type
      loaded.value = true
    } catch (error) {
      /*
       * Skip errors received lately from other clusters, after the view cluster
       * parameter has changed.
       */
      if (error instanceof AuthenticationError) {
        reportAuthenticationError(error)
      } else if (error instanceof PermissionError) {
        reportPermissionError(error)
        unable.value = true
      } else if (!(error instanceof CanceledRequestError) && error instanceof Error) {
        /* Ignore canceled requests errors */
        if (customErrorHandler) {
          customErrorHandler(error)
        } else {
          defaultErrorHandler(error)
        }
      }
    }
  }
  onMounted(() => {
    get()
  })
  return { data, unable, loaded, defaultErrorHandler }
}

export function useClusterDataGetter<Type>(
  cluster: string,
  initialCallback: GatewayAnyClusterApiKey,
  initialParam?: GatewayClusterAPIParam
) {
  let callback = initialCallback
  let param = initialParam
  const data: Ref<Type | undefined> = ref()
  const unable: Ref<boolean> = ref(false)
  const loaded: Ref<boolean> = ref(false)
  const gateway = useGatewayAPI()
  const runtime = useRuntimeStore()
  const { reportAuthenticationError, reportPermissionError } = useErrorsHandler()

  function reportOtherError(error: Error) {
    runtime.reportError(`Server error: ${error.message}`)
    unable.value = true
  }

  async function get() {
    try {
      unable.value = false
      data.value = (await requestClusterAPI(gateway, callback, cluster, param)) as Type
      loaded.value = true
    } catch (error) {
      if (error instanceof AuthenticationError) {
        reportAuthenticationError(error)
      } else if (error instanceof PermissionError) {
        reportPermissionError(error)
        unable.value = true
      } else if (error instanceof Error) {
        reportOtherError(error)
      }
    }
  }

  function setCallback(newCallback: GatewayAnyClusterApiKey) {
    callback = newCallback
    loaded.value = false
    get()
  }

  function setParam(newParam: GatewayClusterAPIParam) {
    param = newParam
    loaded.value = false
    get()
  }

  onMounted(() => {
    get()
  })
  return { data, unable, loaded, setCallback, setParam }
}
