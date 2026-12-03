import apiClient from '../api/axios'
import { API_ENDPOINTS } from '../config/apiEndpoints'

const PATHS = API_ENDPOINTS.EXPERT_LEARNING_PATHS
const STUDENTS = API_ENDPOINTS.EXPERT_STUDENTS

// apiClient trả về body JSON { data, pagination, ... } → lấy phần data.
const data = (response) => response?.data

export const LEVELS = [
  { value: 'BASIC', label: 'Cơ bản' },
  { value: 'INTERMEDIATE', label: 'Trung bình' },
  { value: 'ADVANCED', label: 'Cao cấp' },
]
export const levelLabel = (level) => LEVELS.find((item) => item.value === level)?.label || level || '—'
export const MAX_PERSONAL_PATHS = 3

export const expertLearningPathService = {
  async list(params = {}) {
    return data(await apiClient.get(PATHS, { params }))
  },
  async get(pathId) {
    return data(await apiClient.get(`${PATHS}/${pathId}`))
  },
  async update(pathId, payload) {
    return data(await apiClient.patch(`${PATHS}/${pathId}`, payload))
  },
  // topics: [{ lesson_id, is_optional }] — thứ tự trong mảng là thứ tự học.
  async replaceTopics(pathId, topics) {
    return data(await apiClient.put(`${PATHS}/${pathId}/topics`, { topics }))
  },
  async selectableLessons(search = '') {
    return data(await apiClient.get(`${PATHS}/selectable-lessons`, { params: search ? { search } : {} }))
  },
  async createPersonal(payload) {
    return data(await apiClient.post(`${PATHS}/personal`, payload))
  },
  async archive(pathId) {
    return data(await apiClient.post(`${PATHS}/${pathId}/archive`))
  },
  async studentProgress(studentId) {
    return data(await apiClient.get(`${STUDENTS}/${studentId}/learning-paths`))
  },
  async assignLevel(studentId, level) {
    return data(await apiClient.post(`${STUDENTS}/${studentId}/learning-paths/level`, { level }))
  },
}
